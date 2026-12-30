INSERT INTO tenants(id, slug, status, config_version)
VALUES ('00000000-0000-7000-8000-000000000001','alpha','ACTIVE',1),
       ('00000000-0000-7000-8000-000000000002','beta','ACTIVE',1);

INSERT INTO users(tenant_id,id,external_subject,status)
SELECT id,'00000000-0000-7000-8000-000000000003',slug,'ACTIVE' FROM tenants;

INSERT INTO accounts(tenant_id,id,owner_id,pseudonymous_ref,currency,account_type,normal_side,status)
SELECT tenant_id,'00000000-0000-7000-8000-000000000004',id,'wallet','VND','WALLET','CREDIT','ACTIVE' FROM users;
