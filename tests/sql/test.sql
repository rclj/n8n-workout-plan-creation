-- Behaviour of the SQL files. Any failed assert stops CI.
set role service_role;

do $$
begin
  assert claim_event('e1', 'test'), 'a new event must be accepted';
  assert not claim_event('e1', 'test'), 'the same event must be refused';
  perform finish_event('e1', false);
  assert claim_event('e1', 'test'), 'a failed event must be accepted again';
  perform finish_event('e1', true);
  assert not claim_event('e1', 'test'), 'a finished event must be refused';

  insert into documents (content, metadata, embedding) values
    ('near', '{"exercise_id": "A"}', array_fill(1, array[1536])::vector),
    ('far', '{"exercise_id": "B"}', array_fill(-1, array[1536])::vector);
  assert (select content from match_documents(array_fill(1, array[1536])::vector, 1)) = 'near',
    'the most similar exercise must come first';
end $$;

reset role;

do $$
begin
  assert not has_table_privilege('anon', 'documents', 'select'), 'anon must not read exercises';
  assert not has_table_privilege('anon', 'processed_events', 'select'), 'anon must not read events';
  assert not has_function_privilege('anon', 'claim_event(text, text)', 'execute'), 'anon must not claim events';
end $$;
