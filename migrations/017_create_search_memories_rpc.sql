CREATE OR REPLACE FUNCTION search_user_memories(
  p_user_id UUID,
  p_embedding vector(384),
  p_limit INT DEFAULT 10
)
RETURNS TABLE (
  id UUID,
  content TEXT,
  category TEXT,
  created_at TIMESTAMPTZ,
  similarity FLOAT
)
LANGUAGE SQL STABLE
AS $$
  SELECT id, content, category, created_at,
         1 - (embedding <=> p_embedding) AS similarity
  FROM user_memories
  WHERE user_id = p_user_id
    AND embedding IS NOT NULL
  ORDER BY embedding <=> p_embedding
  LIMIT p_limit;
$$;
