"""RC-T09. Read assigned report pages after a synthetic membership correction."""

from uuid import UUID

from run import check, check_journal, problem
from run_incidents import analyst, payments
from run_reports import act, assign, interaction, receipt, submit
from sandbox import T, sandbox


def exercise(w):
    before = payments(w)
    a, old = analyst(w)
    b, new = analyst(w)
    ids = [str(UUID(check(submit(w, interaction(n)), 201)["id"])) for n in (1, 2)]
    original, other = ids
    left = assign(w, original, a, old, new)
    right = assign(w, other, b, new, old)
    previous = w.call(left, token=old)
    assert check(previous, 200)["items"] == [receipt(w, original, "RECEIVED", 1)]
    assert (
        w.sql("""
        select count(*) from pg_constraint where conrelid='reports'::regclass
        and confrelid='cases'::regclass and contype='f'
    """)
        == "0"
    )
    assert (
        w.sql("""
        select count(*) from information_schema.columns where table_schema='public'
        and table_name='reports' and column_name in ('case_id','primary_case_id')
    """)
        == "0"
    )
    source = UUID(left.split("/")[2])
    target = UUID(right.split("/")[2])
    changed = w.sql(f"""with prior as (
        update case_reports set valid_to=clock_timestamp(), updated_at=clock_timestamp()
        where tenant_id='{T}' and case_id='{source}' and report_id='{original}'
        and valid_to is null returning *
    )
    insert into case_reports(tenant_id,id,case_id,report_id,source,revision,valid_from)
    select tenant_id,gen_random_uuid(),'{target}',report_id,source,revision+1,valid_to from prior
    returning revision""")
    assert changed == "2"
    empty = w.call(left, token=old)
    assert check(empty, 200)["items"] == []
    problem(w.call(right, token=old), 404, "RESOURCE_NOT_FOUND")
    act(w, a, original, "triage", 1, "NO_EVIDENCE", expected="RESOURCE_NOT_FOUND")
    act(w, b, original, "triage", 1, "NO_EVIDENCE")
    expected = sorted(
        [receipt(w, original, "TRIAGED", 2), receipt(w, other, "RECEIVED", 1)],
        key=lambda item: item["id"],
    )

    def rebuild():
        first = check(w.call(right + "?limit=1", token=new), 200)
        assert first["items"] == expected[:1] and first["has_more"]
        query = "?limit=1&cursor=" + first["next_cursor"]
        problem(w.call(left + query, token=new), 400, "MALFORMED_REQUEST")
        problem(w.call(right + query, token=old), 400, "MALFORMED_REQUEST")
        last = check(w.call(right + query, token=new), 200)
        assert last["items"] == expected[1:] and not last["has_more"]
        assert last["next_cursor"] is None
        assert check(w.call(left, token=old), 200)["items"] == []
        assert check(w.call(right, token=new), 200)["items"] == expected

    rebuild()
    w.stop()
    w.start()
    rebuild()
    assert (
        w.sql(f"""select count(*),count(*) filter (where valid_to is null),max(revision)
        from case_reports where tenant_id='{T}' and report_id='{original}'""")
        == "2|1|2"
    )
    assert payments(w) == before
    check_journal(w)
    print(
        "PASS RC-T09 live reassociation, old analyst denied, new triage, scoped pagination, history and restart reconstruction without posting"
    )
    assert previous.headers["ETag"] != empty.headers["ETag"], (
        "report page retained the old ETag after reassociation"
    )
    print("PASS changed report membership invalidates the prior page validator")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    with sandbox(tls=True) as wallet:
        exercise(wallet)
