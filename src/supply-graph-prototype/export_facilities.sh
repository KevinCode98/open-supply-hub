#!/bin/bash

# Export the facilities of the local development database to
# data/facilities.csv, the input of generate_graph.py.
#
# Run from anywhere while the local stack is up (./scripts/start_local_dev).

set -euo pipefail

PROTOTYPE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${PROTOTYPE_DIR}/../.." && pwd)"
OUTPUT="${PROTOTYPE_DIR}/data/facilities.csv"

QUERY="
COPY (
    SELECT
        f.id AS os_id,
        f.name,
        f.address,
        f.country_code,
        round(ST_Y(f.location)::numeric, 5) AS lat,
        round(ST_X(f.location)::numeric, 5) AS lng,
        (
            SELECT string_agg(DISTINCT c.name, ';')
            FROM api_contributor c
            WHERE c.id = ANY(fi.contributors_id)
        ) AS contributors
    FROM api_facility f
    JOIN api_facilityindex fi ON fi.id = f.id
    WHERE NOT f.is_closed IS TRUE
    ORDER BY f.id
) TO STDOUT WITH CSV HEADER
"

mkdir -p "$(dirname "${OUTPUT}")"

cd "${REPO_ROOT}"
docker compose exec -T database \
    psql -U opensupplyhub -d opensupplyhub -v ON_ERROR_STOP=1 -c "${QUERY}" \
    > "${OUTPUT}"

echo "Exported $(($(wc -l < "${OUTPUT}") - 1)) facilities to ${OUTPUT}"
