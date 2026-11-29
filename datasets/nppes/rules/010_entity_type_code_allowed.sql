-- kind: check
-- severity: error
-- Structural check, not a methodology rule.
-- Rows returned have an entity type code that is not 1 (individual) or 2 (organization).
-- An empty code is a null and is not returned: NPPES leaves it empty on some deactivated NPIs.
select _file, _row, npi, entity_type_code
from npidata
where entity_type_code is not null and entity_type_code not in (1, 2);
