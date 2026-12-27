package sentinel;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

@Component
final class IntentStore {
    record Intent(UUID id, long version, long revision, String state, UUID decision, String hash,
                  Instant expiry, boolean expired, boolean fresh, boolean completed, boolean reviewed) {
        boolean terminal() {
            return switch (state) {
                case "POSTED","DENIED","CANCELLED","EXPIRED" -> true;
                default -> false;
            };
        }
        boolean ready() {
            return switch (state) {
                case "ALLOW_READY","WARN_PENDING","STEP_UP_PENDING" -> true;
                default -> false;
            };
        }
        String context(Actor actor) {
            if (!ready() || !fresh || expired) return null;
            return "control/" + actor.tenant() + "/" + actor.user() + "/" + id + "/" + hash + "/"
                + version + "/" + revision + "/" + decision + "/" + expiry;
        }
    }

    private final JdbcTemplate db;
    private final Decisions decisions;
    private final ObjectMapper json;

    IntentStore(JdbcTemplate db, Decisions decisions, ObjectMapper json) {
        this.db = db;
        this.decisions = decisions;
        this.json = json;
    }

    boolean owns(Actor actor, UUID id) {
        return db.queryForObject("""
            select exists(select from transfer_intents where id=? and principal_id=? and tenant_id=?)
            """,Boolean.class,id,actor.user(),actor.tenant());
    }

    Intent current(Actor actor, UUID id) {
        var rows = db.query("""
            select i.*,d.expires_at deadline,least(i.expires_at,i.hold_deadline)<=clock_timestamp() expired,
              (d.expires_at>clock_timestamp() and
               (select count(*) from decision_dependencies x join authority_epochs a
                 using(tenant_id,resource_type,resource_id,resource_version,epoch,scope)
                 where x.tenant_id=i.tenant_id and x.decision_id=d.id)=2
               and wallet_tag_fresh(i.id,d.id)
               and (i.hold_deadline is null or wallet_valid_grant(i.tenant_id,i.id,
                    (d.envelope#>>'{review_scope,review_grant_id}')::uuid))) fresh,
              exists(select from interventions c where c.tenant_id=i.tenant_id and c.decision_id=d.id
                     and c.actor=i.principal_id and c.state='COMPLETED' and c.outcome='SUCCESS'
                     and c.due_at>clock_timestamp()) completed
            from transfer_intents i left join risk_decisions d
              on (i.tenant_id,i.current_decision_id)=(d.tenant_id,d.id)
            where i.tenant_id=? and i.id=? and i.principal_id=? for update of i
            """, (r,n) -> {
                Timestamp expiry = r.getTimestamp("deadline");
                return new Intent(id, r.getLong("intent_version"), r.getLong("state_version"),
                    r.getString("state"), r.getObject("current_decision_id",UUID.class), r.getString("intent_hash"),
                    expiry == null ? null : expiry.toInstant(), r.getBoolean("expired"),
                    r.getBoolean("fresh"), r.getBoolean("completed"),r.getTimestamp("hold_deadline") != null);
            }, actor.tenant(), id, actor.user());
        if (rows.isEmpty()) throw new Fault("RESOURCE_NOT_FOUND");
        return rows.getFirst();
    }

    void create(Actor a, UUID id, UUID recipient, Command c) {
        var b = c.body();
        UUID payer = parse(b.path("payer_account_id").asText(),"RESOURCE_NOT_FOUND");
        long amount = b.path("amount_minor").longValue();
        if (amount<=0 || amount>9007199254740991L || !"VND".equals(b.path("currency").asText()))
            throw new Fault("INVALID_AMOUNT");
        if (b.has("evidence_ids") && !b.get("evidence_ids").isEmpty()) throw new Fault("RESOURCE_NOT_FOUND");
        if (!db.queryForObject("""
            select exists(select from accounts where tenant_id=? and id=? and owner_id=?
                and status='ACTIVE' and account_type='WALLET' and currency='VND')
            """,Boolean.class,a.tenant(),payer,a.user())) throw new Fault("RESOURCE_NOT_FOUND");
        if (!db.queryForObject("""
            select exists(select from recipients r join accounts dest on
                (dest.tenant_id,dest.pseudonymous_ref)=(r.tenant_id,r.destination_ref)
              where r.tenant_id=? and r.id=? and r.owner_id=? and dest.id<>? and dest.status='ACTIVE'
                and dest.account_type='WALLET' and dest.currency='VND')
            """,Boolean.class,a.tenant(),recipient,a.user(),payer)) throw new Fault("INVALID_RECIPIENT");
        String hash = decisions.intentHash(a,id,payer,recipient,amount);
        db.update("""
            insert into transfer_intents(tenant_id,id,payer_account_id,recipient_ref,principal_id,
                amount_minor,currency,intent_hash,state,expires_at,client_reference,device_ref)
            values (?,?,?,?,?,?,'VND',?,'CREATED',clock_timestamp()+interval '30 minutes',?,case when ? then wallet_device(?) end)
            """,a.tenant(),id,payer,recipient,a.user(),amount,hash,b.get("client_reference").textValue(),decisions.shadowEnabled(),a.session());
        var payload = json.createObjectNode().put("payer_account_id",payer.toString())
            .put("recipient_ref",recipient.toString()).put("amount_minor",amount).put("currency","VND");
        emit(a,id,payer,1,"payments.intent.v1",payload,c.trace());
        move(a,current(a,id),"EVALUATING",c.trace());
    }

    static UUID parse(String s, String code) {
        try {
            UUID value = UUID.fromString(s);
            if (value.toString().equals(s)) return value;
        } catch (IllegalArgumentException e) {
            throw new Fault(code);
        }
        throw new Fault(code);
    }

    Intent move(Actor a, Intent i, String next, String trace) {
        if (i.terminal()) throw new Fault("STATE_CONFLICT");
        if (Set.of("RETRY_REQUIRED","CANCELLED","EXPIRED").contains(next))
            db.queryForMap("select wallet_invalidate(?,?)",i.id,next);
        if (db.update("""
            update transfer_intents set state=?,state_version=state_version+1,updated_at=clock_timestamp()
            where tenant_id=? and principal_id=? and id=? and state_version=?
            """,next,a.tenant(),a.user(),i.id,i.revision)!=1) throw new Fault("VERSION_CONFLICT");
        var data = json.createObjectNode().put("intent_id",i.id.toString())
            .put("resource_ref",i.id.toString()).put("status",next);
        emit(a,i.id,i.id,i.revision+1,"payments.status.v1",data,trace);
        return current(a,i.id);
    }

    void audit(Actor a, UUID id, String action, String trace) {
        db.update("""
            insert into audit_log(tenant_id,id,actor_ref,action,resource_ref,after_hash,trace_id,at,retention_class)
            select tenant_id,gen_random_uuid(),principal_id,?,id,
              contract_digest(jsonb_build_array(state,state_version,current_decision_id,intent_hash)),
              ?,clock_timestamp(),'FINANCIAL' from transfer_intents
            where tenant_id=? and principal_id=? and id=?
            """,action,trace,a.tenant(),a.user(),id);
    }

    private void emit(Actor a, UUID id, UUID partition, long revision, String type, ObjectNode payload, String trace) {
        db.update("""
            insert into outbox(tenant_id,producer_source,aggregate_type,aggregate_id,aggregate_version,
             event_type,schema_version,partition_key,causation_id,correlation_id,trace_id,payload,occurred_at,available_at)
            values (?,'/sentinel/core','transfer',?,?,?,1,?,?,?,?,?::jsonb,clock_timestamp(),clock_timestamp())
            """,a.tenant(),id,revision,type,json.createArrayNode().add(a.tenant().toString()).add(partition.toString()).toString(),
                id,id,trace,payload.toString());
        audit(a,id,type,trace);
    }

    ObjectNode identity(Intent i) {
        return json.createObjectNode().put("transfer_id",i.id.toString())
            .put("intent_version",i.version).put("state_version",i.revision);
    }

    ObjectNode project(Actor a, Intent i) {
        var body = identity(i).put("state",i.state);
        return switch (i.state) {
            case "POSTED" -> db.queryForObject("""
                select p.id,p.posted_at,i.amount_minor,i.currency from ledger_postings p
                join transfer_intents i on (i.tenant_id,i.id)=(p.tenant_id,p.transfer_id)
                where p.tenant_id=? and p.transfer_id=? and i.principal_id=?
                """, (r,n) -> body.put("receipt_id",r.getString("id"))
                    .put("posted_at",r.getTimestamp("posted_at").toInstant().toString())
                    .put("amount_minor",r.getLong("amount_minor")).put("currency",r.getString("currency")),
                    a.tenant(),i.id,a.user());
            case "CREATED","EVALUATING","CANCELLED","EXPIRED" -> body;
            case "RETRY_REQUIRED" -> {
                if (i.decision == null || db.queryForObject("""
                        select action is null from risk_decisions where tenant_id=? and id=?
                        """,Boolean.class,a.tenant(),i.decision)) {
                    if (i.decision == null) throw new Fault("REEVALUATION_REQUIRED",i.id);
                    yield decisions.project(a,i.id);
                }
                body.put("decision_id",i.decision.toString()).putNull("action").putNull("expires_at")
                    .put("operational_status","RETRY_REQUIRED");
                body.putArray("allowed_actions").add("RETRY").add("CANCEL").add("STATUS");
                boolean funds = db.queryForObject("""
                        select exists(select from wallet_results where tenant_id=? and principal_id=?
                            and transfer_id=? and version=? and error_code='INSUFFICIENT_FUNDS_AFTER_REVIEW')
                        """,Boolean.class,a.tenant(),a.user(),i.id,i.revision);
                var notice = body.putObject("user_notice");
                if (funds) {
                    notice.put("title","Số dư không đủ khi xác nhận sau khi duyệt. Tiền chưa chuyển.")
                            .put("message_key","INSUFFICIENT_FUNDS_AFTER_REVIEW")
                            .putArray("recommended_next_steps").add("RETRY").add("CANCEL");
                } else {
                    notice.put("title","Retry required").put("message_key","RETRY_REQUIRED")
                            .putArray("recommended_next_steps").add("RETRY");
                }
                yield body;
            }
            default -> {
                ObjectNode projection = decisions.project(a,i.id);
                if (i.completed && i.ready())
                    projection.putArray("allowed_actions").add("CONFIRM").add("CANCEL").add("STATUS");
                yield projection;
            }
        };
    }
}
