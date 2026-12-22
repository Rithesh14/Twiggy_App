-- Dedicated local demo database only. No ports are published for PostgreSQL or Auth.
CREATE ROLE twiggy_runtime NOLOGIN;
CREATE ROLE twiggy_demo LOGIN PASSWORD 'demo-only-runtime';
GRANT twiggy_runtime TO twiggy_demo;
