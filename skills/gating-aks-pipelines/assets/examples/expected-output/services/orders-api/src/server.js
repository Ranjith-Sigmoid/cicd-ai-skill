const express = require('express')
const app = express()
const port = process.env.PORT || 3000
const catalogUrl = process.env.CATALOG_API_URL
const dbUrl = process.env.DATABASE_URL
const redisUrl = process.env.REDIS_URL

app.get('/health', (_req, res) => res.json({ status: 'ok' }))
app.get('/orders', async (_req, res) => res.json([]))

app.listen(port, () => console.log(`orders-api listening on ${port}`))
