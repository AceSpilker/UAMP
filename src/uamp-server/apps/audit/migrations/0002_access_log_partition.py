"""把 access_log 改造为按月分区表（只能在空表上执行，所以放在建表之后的第二个迁移里）。

MySQL 不允许把分区子句与其他 ALTER 子句写进同一条语句，也不接受给分区操作加 ALGORITHM / LOCK，
所以是两条语句：先把 request_time 并入主键，再建一个只含兜底分区的分区表。
具体的月份分区由 partition_maintain 按部署当月生成，不写死在迁移里。
"""
from django.db import migrations

# ① 分区表的每条唯一键都必须包含分区键：先把 request_time 并入主键
ADD_REQUEST_TIME_TO_PK = (
    "ALTER TABLE access_log DROP PRIMARY KEY, ADD PRIMARY KEY (id, request_time), ALGORITHM=INPLACE, LOCK=NONE"
)
# ② 再做分区，此时只有一个兜底分区（维护任务失败时日志仍可写入）
PARTITION_BY_MONTH = (
    "ALTER TABLE access_log PARTITION BY RANGE COLUMNS(request_time) ("
    "PARTITION pmax VALUES LESS THAN (MAXVALUE))"
)
# 对应的回滚
REMOVE_PARTITIONING = "ALTER TABLE access_log REMOVE PARTITIONING"
RESTORE_PK = "ALTER TABLE access_log DROP PRIMARY KEY, ADD PRIMARY KEY (id)"


class Migration(migrations.Migration):
    dependencies = [("audit", "0001_initial")]

    operations = [
        migrations.RunSQL(ADD_REQUEST_TIME_TO_PK, RESTORE_PK),
        migrations.RunSQL(PARTITION_BY_MONTH, REMOVE_PARTITIONING),
    ]
