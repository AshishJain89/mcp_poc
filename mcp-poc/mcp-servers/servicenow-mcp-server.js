// servicenow-mcp-server.js
// A production-ready Express server that proxies simplified endpoints
// to ServiceNow Table API (incident). Uses axios with Basic Auth.
//
// ENV required (see .env.example):
// SERVICENOW_URL, SERVICENOW_USER, SERVICENOW_PASSWORD, PORT_SERVICENOW (optional), LOG_LEVEL (optional), MCP_SHARED_SECRET (optional)

require('dotenv').config();
const express = require('express');
const morgan = require('morgan');
const axios = require('axios');

const app = express();
app.use(express.json({ limit: '1mb' }));
app.use(morgan(process.env.LOG_LEVEL || 'dev'));

// --- Config ---
const PORT = process.env.PORT_SERVICENOW || 3002;
const SERVICENOW_URL = (process.env.SERVICENOW_URL || '').replace(/\/$/, '');
const SERVICENOW_USER = process.env.SERVICENOW_USER;
const SERVICENOW_PASSWORD = process.env.SERVICENOW_PASSWORD;
const MCP_SHARED_SECRET = process.env.MCP_SHARED_SECRET || null;

if (!SERVICENOW_URL || !SERVICENOW_USER || !SERVICENOW_PASSWORD) {
  console.error('[servicenow-mcp] Missing configuration. Please set SERVICENOW_URL, SERVICENOW_USER, SERVICENOW_PASSWORD');
  process.exit(1);
}

// Optional shared-secret auth between internal services
if (MCP_SHARED_SECRET) {
  app.use((req, res, next) => {
    const provided = req.get('x-mcp-secret');
    if (provided !== MCP_SHARED_SECRET) {
      return res.status(401).json({ error: 'unauthorized' });
    }
    next();
  });
}

// --- ServiceNow axios client ---
const snClient = axios.create({
  baseURL: `${SERVICENOW_URL}/api/now`,
  headers: {
    'Accept': 'application/json',
    'Content-Type': 'application/json'
  },
  auth: {
    username: SERVICENOW_USER,
    password: SERVICENOW_PASSWORD,
  },
  timeout: 20000,
});

// Centralized axios error formatter
function sendAxiosError(res, err, fallbackMessage) {
  const status = err.response?.status || 500;
  const data = err.response?.data || { message: err.message };
  return res.status(status).json({ error: fallbackMessage, details: data });
}

// --- Routes ---

// Health/liveness
app.get('/health', (req, res) => {
  res.json({ status: 'ok', service: 'servicenow-mcp-server' });
});

// Create Incident
// POST /incident
// Body: any fields accepted by SN incident table (e.g., short_description, description, priority, assignment_group, caller_id)
app.post('/incident', async (req, res) => {
  try {
    const payload = req.body || {};
    const { data } = await snClient.post('/table/incident', payload);
    return res.status(201).json({ result: data.result });
  } catch (err) {
    return sendAxiosError(res, err, 'Failed to create incident');
  }
});

// Get Incident by sys_id
// GET /incident/:sys_id?fields=number,short_description&display_value=true
app.get('/incident/:sys_id', async (req, res) => {
  try {
    const { sys_id } = req.params;
    const { fields, display_value } = req.query;

    const params = {};
    if (fields) params.sysparm_fields = String(fields);
    if (typeof display_value !== 'undefined') params.sysparm_display_value = String(display_value);

    const { data } = await snClient.get(`/table/incident/${encodeURIComponent(sys_id)}`, { params });
    return res.json({ result: data.result });
  } catch (err) {
    return sendAxiosError(res, err, 'Failed to fetch incident');
  }
});

// Query incidents with sysparm_query
// GET /incidents?query=active=true^priority=1&limit=10&offset=0&fields=number,short_description&display_value=true
app.get('/incidents', async (req, res) => {
  try {
    const { query, limit, offset, fields, display_value, order_by } = req.query;

    const params = {
      sysparm_query: query || '',
    };
    if (limit) params.sysparm_limit = String(limit);
    if (offset) params.sysparm_offset = String(offset);
    if (fields) params.sysparm_fields = String(fields);
    if (typeof display_value !== 'undefined') params.sysparm_display_value = String(display_value);
    if (order_by) params.sysparm_query = params.sysparm_query ? `${params.sysparm_query}^ORDERBY${order_by}` : `ORDERBY${order_by}`;

    const { data } = await snClient.get('/table/incident', { params });
    return res.json({ result: data.result });
  } catch (err) {
    return sendAxiosError(res, err, 'Failed to search incidents');
  }
});

// Update Incident
// PATCH /incident/:sys_id  (partial update)
app.patch('/incident/:sys_id', async (req, res) => {
  try {
    const { sys_id } = req.params;
    const payload = req.body || {};
    const { data } = await snClient.patch(`/table/incident/${encodeURIComponent(sys_id)}`, payload);
    return res.json({ result: data.result });
  } catch (err) {
    return sendAxiosError(res, err, 'Failed to update incident');
  }
});

// Close/Resolve Incident (helper route that sets state to Resolved and adds a close code)
// POST /incident/:sys_id/resolve { close_code, close_notes }
app.post('/incident/:sys_id/resolve', async (req, res) => {
  try {
    const { sys_id } = req.params;
    const { close_code = 'Closed/Resolved by Caller', close_notes = 'Resolved via API' } = req.body || {};

    const payload = {
      state: '6', // Resolved
      close_code,
      close_notes,
    };

    const { data } = await snClient.patch(`/table/incident/${encodeURIComponent(sys_id)}`, payload);
    return res.json({ result: data.result });
  } catch (err) {
    return sendAxiosError(res, err, 'Failed to resolve incident');
  }
});

// --- Start server ---
app.listen(PORT, () => {
  console.log(`ServiceNow MCP server listening on port ${PORT}`);
});
