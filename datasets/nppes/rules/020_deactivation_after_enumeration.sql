-- kind: check
-- severity: error
-- Structural check, not a methodology rule.
-- Rows returned have a deactivation date earlier than the enumeration date.
-- Dates are stored as YYYY-MM-DD text, so comparing them as text compares them as dates.
-- A row with either date empty is not returned.
select _file, _row, npi, provider_enumeration_date, npi_deactivation_date
from npidata
where npi_deactivation_date < provider_enumeration_date;
