# Deploy FleetDesk with Supabase and Render

## Configure Django locally

Run backend commands from `backend` with its virtual environment activated.

```powershell
python -m pip install -r requirements.txt
python manage.py check
```

Set `DB_PASSWORD` in `backend/.env` to the database password from the Supabase project. For a password containing spaces or `#`, wrap it in single quotes in `.env`. For a fresh checkout, copy `backend/.env.example` to `backend/.env` and copy the Session Pooler settings from Supabase's **Connect** dialog. Local Django settings can also come from the existing project-root `.env`. Keep the hosted database settings in `backend/.env` or Render's environment so the project-root `.env` can continue to supply the local Compose service.

Use the Session Pooler on port `5432`. Django requires SSL for `DATABASE_URL` and `DB_*`, sets a 10-second connection timeout, and closes connections at the end of each request. The existing local Compose `DEV_DB_*` settings still work with its local PostgreSQL service, which can run without TLS. An explicit `DATABASE_URL` takes priority over the individual connection variables. Percent-encode special characters in the URI password. [Supabase connection modes](https://supabase.com/docs/guides/database/connecting-to-postgres)

After entering the password, verify the target and review the migration plan. These commands don’t apply migrations.

```powershell
python manage.py shell -c "from django.db import connection; c = connection.cursor(); c.execute('SELECT current_database(), current_user'); print(c.fetchone()); c.close()"
python manage.py migrate --plan
```

Confirm the Supabase project, intended schema, and source data before running `migrate`. Use an empty Django destination for a data import. The initial rental migration installs `btree_gist` for its booking overlap constraint. If the database role cannot install it, use the Supabase dashboard to enable it and make its schema available on Django's PostgreSQL search path. For a project accessed only through Django, disable the Supabase Data API before creating tables. [Supabase extensions](https://supabase.com/docs/guides/database/extensions) · [Supabase Data API security](https://supabase.com/docs/guides/api/securing-your-api)

## Choose the data source

This checkout had no SQLite file. The PostgreSQL database configured by the project-root `.env` did contain users, vehicles, customers, rentals, expenses, service records, and challans. Confirm whether those are the records you want on Supabase. If that local PostgreSQL database is the source, take a `pg_dump` backup, restore it to a disposable local PostgreSQL database, and use the legacy `DEV_DB_*` environment variables to point Django at the copy. Review `migrate --plan` and bring that copy up to date before using the fixture export procedure below. The recorded local migration plan included `services.0004`, which removes `next_service_date`. Keep the pre-migration backup if you need those historical values.

## Transfer an existing SQLite database

If you have an older SQLite database with records, pause writes during the final export and keep a verified backup of the database and any associated uploads outside the checkout. Use the SQLite backup API or shell `.backup` command to capture a consistent copy, including committed data still in the WAL. Run `PRAGMA integrity_check` on the copy and record per-table counts before exporting. Keep the original SQLite database and the original migrations.

1. Use the SQLite-capable version of the application that matches the backup's schema. Point it at a **copy** of the backup, confirm it is using SQLite, and run the following commands in that checkout. Substitute your own private directory. The main fixture retains IDs and uses natural keys for references to permissions and content types. The second fixture supplies those definitions, including any custom permissions, by natural key.

   ```powershell
   python manage.py dumpdata --all --natural-foreign --exclude contenttypes.contenttype --exclude auth.permission --output C:/private/fleetdesk/records.json
   python manage.py dumpdata --all --natural-foreign --natural-primary --output C:/private/fleetdesk/definitions.json contenttypes.contenttype auth.permission
   ```

2. Compare the source models and fields with this checkout. If they differ, adapt a copy of the fixtures to the current models and document the mapping before importing. In particular, the current migrations renamed `agreed_amount` to `total_price`, combined the three service amount fields into `total_amount`, and removed some fields. Preserve removed values in the source archive. Review active and reserved rentals for overlapping allocation windows on the same vehicle. PostgreSQL also enforces field lengths and numeric bounds that SQLite may have accepted. Rehearse the import on a disposable local PostgreSQL database and resolve any differences before the hosted import. The current migrations include a PostgreSQL-specific exclusion constraint, so they cannot be run on the SQLite source.
3. Once the destination and transfer are confirmed, run these commands from this backend. Apply the schema first and load both fixture files in one transaction. Run `setup_roles` afterward to add any missing default groups.

   ```powershell
   python manage.py migrate
   python manage.py loaddata C:/private/fleetdesk/definitions.json C:/private/fleetdesk/records.json
   python manage.py setup_roles
   ```

4. Compare counts and spot-check users and group memberships, vehicle availability, bookings, expenses, service totals, and challan attachments. Test signing in and creating a record after the import. Django resets sequences for loaded models. Copy uploaded documents separately to the configured storage with their relative paths intact. Keep the database backup and fixtures private because they can contain password hashes and customer information. [Django fixture commands](https://docs.djangoproject.com/en/5.2/ref/django-admin/#dumpdata)

For a confirmed fresh database without records to import, run `python manage.py migrate`, `python manage.py setup_roles`, and `python manage.py createsuperuser`.

## Configure Render

- Create a Python web service from the backend repository and leave Render's Root Directory blank. Use `pip install -r requirements.txt && python manage.py collectstatic --noinput` as the build command and `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 1` as the start command. Apply the first migrations manually from an authorized machine using the procedure above. [Render Django deployment](https://render.com/docs/deploy-django)
- Set `DATABASE_URL` as a secret with the Session Pooler URI. Set `DJANGO_DEBUG=false`, a strong `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` to the API hostname without a scheme, and `CORS_ALLOWED_ORIGINS` to the frontend HTTPS origin. Set the React build variable `VITE_API_BASE_URL` to `https://<api-host>/api`.
- WhiteNoise serves the collected assets, including Django admin CSS and JavaScript, under `/static/`. After deployment, open `/admin/` and verify that its CSS and JavaScript requests return HTTP 200. Configure durable private storage for challan documents. Render's free service loses local uploads on restart, redeploy, or idle spin-down. [Render free service limits](https://render.com/docs/free)
