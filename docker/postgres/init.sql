-- Initialize extensions and logical schemas for Jobbie
-- Separation of concerns:
--   oltp: Normalized 3NF transactional tables + pgvector embeddings
--   dw:   Dimensional Star Schema for Business Intelligence (OLAP)

CREATE EXTENSION IF NOT EXISTS vector;

CREATE SCHEMA IF NOT EXISTS oltp;
CREATE SCHEMA IF NOT EXISTS dw;
