REVOKE ALL ON ALL TABLES IN SCHEMA public FROM folio_app;
GRANT USAGE ON SCHEMA public TO folio_app;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO folio_app;
GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA public TO folio_app;
GRANT INSERT ON audit, searches, report_files, policies, alert_sources, trade_parties, trades, case_members, outcomes TO folio_app;
GRANT INSERT, UPDATE ON alerts,cases,users,suppressions,suppression_checks,trade_rules,retention TO folio_app;
GRANT UPDATE ON settings TO folio_app;
GRANT INSERT, UPDATE, DELETE ON sessions,jobs,rows,monitored,login_limits,oidc_flows,suppression_retry TO folio_app;
