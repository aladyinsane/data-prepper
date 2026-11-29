-- kind: check
-- severity: error
-- Structural check, not a methodology rule.
-- Rows returned have an NPI that is not a 10 digit number (1000000000 to 9999999999).
select _file, _row, npi
from npidata
where npi < 1000000000 or npi > 9999999999;
