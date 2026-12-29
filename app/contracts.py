"""Explicit actor contracts: dot-path fields and nested reply traversal."""


def field(row,path):
    value=row
    for key in path.split('.'):
        if not isinstance(value,dict) or key not in value:
            return None
        value=value[key]
    return value


def flatten(row,config,parent_id=None,parent_kind='post'):
    kind=config.get('kind','post')
    item={key:field(row,path) for key,path in config['mapping'].items() if field(row,path) is not None}
    item['kind']=kind
    if item.get('external_id') is not None:
        item['external_id']=str(item['external_id'])
    if kind!='post':
        item['parent_external_id']=str(item.get('parent_external_id') or parent_id or '')
        item['parent_kind']=item.get('parent_kind') or parent_kind
    yield item
    children=config.get('children')
    if children:
        rows=field(row,children['field']) or []
        if not isinstance(rows,list):
            raise ValueError('Children contract requires an array')
        if rows and not item.get('external_id'):
            raise ValueError('Nested children require a stable parent ID')
        for child in rows:
            yield from flatten(child,children['contract'],item['external_id'],kind)
