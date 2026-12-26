-- Keep a database login exclusive to one tenant even across concurrent provisioning.
CREATE UNIQUE INDEX compensation_login_exclusive ON compensation_operators(login);
ALTER TABLE compensation_operators
    DROP CONSTRAINT compensation_operators_pkey,
    ADD PRIMARY KEY (tenant_id,login);
