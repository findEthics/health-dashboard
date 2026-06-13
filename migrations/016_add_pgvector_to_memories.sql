CREATE EXTENSION IF NOT EXISTS vector;

ALTER TABLE user_memories ADD COLUMN IF NOT EXISTS embedding vector(384);

CREATE INDEX IF NOT EXISTS idx_user_memories_embedding
  ON user_memories USING hnsw (embedding vector_cosine_ops);
