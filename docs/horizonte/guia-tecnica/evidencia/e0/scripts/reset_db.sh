#!/bin/bash
# Borra y recrea la base del spike
docker exec -i spk-e0-pg psql -U aquality_app -d postgres -X -q -c "DROP DATABASE IF EXISTS aquality WITH (FORCE)" -c "CREATE DATABASE aquality"
