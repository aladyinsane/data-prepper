-- Number of reports per provider number. A structural count, not a methodology choice.
select PRVDR_NUM, count(*) as reports
from rpt
group by PRVDR_NUM
order by PRVDR_NUM;
