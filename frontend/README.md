# Frontend

Follow the [project setup](../README.md#first-time-setup) to configure Supabase
and start FastAPI. In `frontend/.env.local`, set `NEXT_PUBLIC_SUPABASE_URL`
and `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`. The API defaults to
`http://localhost:8000` unless you change `NEXT_PUBLIC_API_URL`.

From this directory, run `npm ci` once and `npm run dev` to start Next.js.
Open [the workspace](http://localhost:3000/workspace) to upload a CV, search
and export results. Use [profile settings](http://localhost:3000/profile)
to edit saved details.

Run `npm test`, `npm run lint` and `npm run build` to check changes.
