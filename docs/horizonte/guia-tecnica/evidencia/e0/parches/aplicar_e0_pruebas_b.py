import pathlib, sys
R = pathlib.Path(sys.argv[1])
F = R / "tests/test_f13_organizaciones.py"
s = F.read_text()
viejo = """             WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('v', 'm')
               AND c.relname NOT IN ('geometry_columns', 'geography_columns')
               AND NOT coalesce('security_invoker=true' = ANY (c.reloptions), false)
        \"\"\")
        ).scalars()
        assert list(sin_invoker) == []
"""
nuevo = """             WHERE c.relnamespace = 'public'::regnamespace AND c.relkind = 'v'
               AND c.relname NOT IN ('geometry_columns', 'geography_columns')
               AND NOT coalesce('security_invoker=true' = ANY (c.reloptions), false)
        \"\"\")
        ).scalars()
        assert list(sin_invoker) == []
        # E0.8: una vista materializada guarda filas de todas las organizaciones y no admite
        # security_invoker; por eso aquality_rls no puede leer ninguna (solo grafana_bi)
        legibles = db.execute(
            text(\"\"\"
            SELECT c.relname FROM pg_class c
             WHERE c.relnamespace = 'public'::regnamespace AND c.relkind = 'm'
               AND has_table_privilege('aquality_rls', c.oid, 'SELECT')
        \"\"\")
        ).scalars()
        assert list(legibles) == []
"""
assert s.count(viejo) == 1
F.write_text(s.replace(viejo, nuevo)); print("ok")
