CREATE TABLE IF NOT EXISTS users(
 username TEXT PRIMARY KEY, role TEXT NOT NULL CHECK(role IN ('Analyst','Reviewer','Admin','Auditor')),
 password_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, failures INTEGER NOT NULL DEFAULT 0,
 locked_until TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, username TEXT NOT NULL REFERENCES users, expires TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings(singleton INTEGER PRIMARY KEY CHECK(singleton=1), four_eyes INTEGER NOT NULL);
INSERT OR IGNORE INTO settings VALUES (1,1);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, at TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL,
 subject TEXT NOT NULL, detail TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS audit_filter ON audit(action,actor,id);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit BEGIN SELECT RAISE(ABORT,'Append-only audit'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT,'Append-only audit'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_replace BEFORE INSERT ON audit WHEN EXISTS(SELECT 1 FROM audit WHERE id=NEW.id)
 BEGIN SELECT RAISE(ABORT,'Append-only audit'); END;
CREATE TABLE IF NOT EXISTS searches(id INTEGER PRIMARY KEY, created TEXT NOT NULL, actor TEXT NOT NULL, result TEXT NOT NULL,
 policy TEXT NOT NULL, job TEXT, row_number INTEGER, UNIQUE(job,row_number));
CREATE TRIGGER IF NOT EXISTS search_no_update BEFORE UPDATE ON searches BEGIN SELECT RAISE(ABORT,'Historical evidence'); END;
CREATE TRIGGER IF NOT EXISTS search_no_delete BEFORE DELETE ON searches BEGIN SELECT RAISE(ABORT,'Historical evidence'); END;
CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY, search_id INTEGER NOT NULL REFERENCES searches, position INTEGER NOT NULL,
 created TEXT NOT NULL, kind TEXT NOT NULL, source TEXT NOT NULL, record_id TEXT NOT NULL, listed TEXT NOT NULL, score REAL NOT NULL,
 state TEXT NOT NULL, assignee TEXT REFERENCES users, customer TEXT NOT NULL, customer_hash TEXT NOT NULL, record_hash TEXT NOT NULL,
 suppression_id INTEGER REFERENCES suppressions, UNIQUE(search_id,position));
CREATE INDEX IF NOT EXISTS queue_lookup ON alerts(state,created,score);
CREATE TABLE IF NOT EXISTS cases(id INTEGER PRIMARY KEY REFERENCES alerts, opened TEXT NOT NULL, opened_by TEXT NOT NULL REFERENCES users,
 four_eyes INTEGER NOT NULL, decision TEXT, comment TEXT, proposed TEXT, decided_by TEXT REFERENCES users,
 approved TEXT, approved_by TEXT REFERENCES users, CHECK(approved_by IS NULL OR approved_by<>decided_by));
CREATE TABLE IF NOT EXISTS suppressions(id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL REFERENCES cases, customer TEXT NOT NULL,
 source TEXT NOT NULL, record_id TEXT NOT NULL, customer_hash TEXT NOT NULL, record_hash TEXT NOT NULL,
 actor TEXT NOT NULL, reason TEXT NOT NULL, created TEXT NOT NULL, expires TEXT NOT NULL, ended TEXT);
CREATE INDEX IF NOT EXISTS suppression_lookup ON suppressions(customer,source,record_id) WHERE ended IS NULL;
CREATE TABLE IF NOT EXISTS migrations(name TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS report_files(id INTEGER PRIMARY KEY, kind TEXT NOT NULL, subject INTEGER NOT NULL,
 fmt TEXT NOT NULL, evidence_digest TEXT NOT NULL, created TEXT NOT NULL, bytes BLOB NOT NULL,
 UNIQUE(kind,subject,fmt,evidence_digest));
CREATE TABLE IF NOT EXISTS alert_sources(alert_id INTEGER NOT NULL REFERENCES alerts, source TEXT NOT NULL,
 PRIMARY KEY(alert_id,source));
CREATE INDEX IF NOT EXISTS list_source_index ON alert_sources(source,alert_id);
CREATE TABLE IF NOT EXISTS suppression_checks(rule_id INTEGER PRIMARY KEY REFERENCES suppressions, generation TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS report_no_update BEFORE UPDATE ON report_files BEGIN SELECT RAISE(ABORT,'Archived report'); END;
CREATE TRIGGER IF NOT EXISTS report_no_delete BEFORE DELETE ON report_files BEGIN SELECT RAISE(ABORT,'Archived report'); END;
CREATE TRIGGER IF NOT EXISTS search_no_replace BEFORE INSERT ON searches
 WHEN EXISTS(SELECT 1 FROM searches WHERE id=NEW.id OR (job=NEW.job AND row_number=NEW.row_number))
 BEGIN SELECT RAISE(ABORT,'Historical evidence'); END;
CREATE INDEX IF NOT EXISTS recent_customer_search ON searches(json_extract(result,'$.query.customer_ref'),id DESC);

CREATE TABLE IF NOT EXISTS trade_rules (
 id INTEGER PRIMARY KEY, category TEXT NOT NULL, selector TEXT NOT NULL, label TEXT NOT NULL,
 source TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS trades (
 id INTEGER PRIMARY KEY, created TEXT NOT NULL, actor TEXT NOT NULL, reference TEXT NOT NULL,
 inputs TEXT NOT NULL, flags TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS trade_parties (
 trade_id INTEGER NOT NULL REFERENCES trades, party TEXT NOT NULL, search_id INTEGER UNIQUE NOT NULL REFERENCES searches,
 PRIMARY KEY(trade_id,party));
CREATE INDEX IF NOT EXISTS alerts_customer_record ON alerts(customer,source,record_id,id DESC);
CREATE TABLE IF NOT EXISTS monitored (
 id INTEGER PRIMARY KEY, list_name TEXT NOT NULL, customer TEXT NOT NULL UNIQUE,
 query TEXT NOT NULL, providers TEXT NOT NULL, generation TEXT NOT NULL DEFAULT '', last_run TEXT,
 active_hits TEXT NOT NULL DEFAULT '{}', latest_search INTEGER REFERENCES searches,
 next_attempt TEXT NOT NULL DEFAULT '', revision INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS suppression_retry(rule_id INTEGER PRIMARY KEY REFERENCES suppressions, retry_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS case_members(alert_id INTEGER PRIMARY KEY REFERENCES alerts, case_id INTEGER NOT NULL REFERENCES cases);
CREATE INDEX IF NOT EXISTS member_case ON case_members(case_id);
CREATE TABLE IF NOT EXISTS oidc_links(issuer TEXT NOT NULL, subject TEXT NOT NULL, username TEXT NOT NULL REFERENCES users, PRIMARY KEY(issuer,subject));
CREATE TABLE IF NOT EXISTS oidc_flows(state_hash TEXT PRIMARY KEY,browser_hash TEXT NOT NULL,nonce TEXT NOT NULL,verifier TEXT NOT NULL,expires TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS login_limits(client_hash TEXT PRIMARY KEY,started TEXT NOT NULL,attempts INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS retention(singleton INTEGER PRIMARY KEY CHECK(singleton=1), draft_days INTEGER NOT NULL, raw_days INTEGER NOT NULL);
INSERT INTO retention VALUES(1,30,90) ON CONFLICT(singleton) DO NOTHING;
