const express = require('express');
const { Pool } = require('pg');
const app = express();
const pool = new Pool({ connectionString: process.env.DATABASE_URL });
app.get('/healthz', (_req, res) => res.send('ok'));
app.get('/orders', async (_req, res) => res.json((await pool.query('select 1')).rows));
app.listen(process.env.PORT || 3000);
