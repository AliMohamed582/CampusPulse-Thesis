def delete_tree(db,content_id):
    db.execute('''WITH RECURSIVE tree AS (
      SELECT id,source_id,kind,external_id FROM content WHERE id=%s
      UNION SELECT c.id,c.source_id,c.kind,c.external_id FROM content c JOIN tree t ON c.parent_id=t.id)
      INSERT INTO deletion_tombstones(source_id,kind,external_id)
      SELECT source_id,kind,external_id FROM tree ON CONFLICT DO NOTHING''',(content_id,))
    db.execute('DELETE FROM content WHERE id=%s',(content_id,))
    db.execute("INSERT INTO admin_audit(action,record_id) VALUES('deleted_with_descendants',%s)",(content_id,))
