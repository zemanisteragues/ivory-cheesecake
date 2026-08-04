#!/usr/bin/env bash
# Load the Ivory dump into a MySQL server and run sanity checks.
#
# Usage:
#   MYSQL_PWD=yourpass ./ivory/scripts/verify_load.sh [host] [port] [user] [db]
#
# Defaults: host=127.0.0.1 port=3306 user=root db=ivory
set -euo pipefail

HOST="${1:-127.0.0.1}"
PORT="${2:-3306}"
USER="${3:-root}"
DB="${4:-ivory}"

ROOT_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
DUMP="$ROOT_DIR/ivory/sql/ivory_dump.sql"

mysql_cmd() { mysql --protocol=TCP -h"$HOST" -P"$PORT" -u"$USER" "$@"; }

echo ">> creating database $DB"
mysql_cmd -e "DROP DATABASE IF EXISTS \`$DB\`;
CREATE DATABASE \`$DB\` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;"

echo ">> loading $DUMP"
mysql_cmd "$DB" < "$DUMP"

echo ">> sanity checks"
mysql_cmd "$DB" -t -e "
SELECT 'orders' AS table_name, COUNT(*) AS rows FROM orders
UNION ALL SELECT 'order_items', COUNT(*) FROM order_items
UNION ALL SELECT 'customers', COUNT(*) FROM customers
UNION ALL SELECT 'reviews', COUNT(*) FROM reviews;
SELECT COUNT(*) AS analytics_views
FROM information_schema.views WHERE table_schema='$DB';
"
echo ">> OK"
