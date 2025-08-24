// rundeck-mcp-server.js

require('dotenv').config();
const express = require('express');
const morgan = require('morgan');
const axios = require('axios');

const app = express();
app.use(express.json());
app.use(morgan(process.env.LOG_LEVEL || 'dev'));

// Config
const PORT = process.env.PORT_RUNDECK || 3001;
const RUNDECK_URL = process.env.RUNDECK_URL;
const RUNDECK_TOKEN = process.env.RUNDECK_TOKEN;

if (!RUNDECK_URL || !RUNDECK_TOKEN) {
  console.error('Missing Rundeck configuration. Please set RUNDECK_URL and RUNDECK_TOKEN in .env');
  process.exit(1);
}

// Create axios instance for Rundeck API
const rundeckClient = axios.create({
  baseURL: RUNDECK_URL,
  headers: {
    'X-Rundeck-Auth-Token': RUNDECK_TOKEN,
    'Content-Type': 'application/json',
  },
  timeout: 15000,
});

// Health check
app.get('/health', (req, res) => {
  res.json({ status: 'ok', service: 'rundeck-mcp-server' });
});

// Endpoint: Trigger a Rundeck job
app.post('/job/:jobId/run', async (req, res) => {
  const { jobId } = req.params;
  const { options } = req.body || {}; // job options

  try {
    const response = await rundeckClient.post(`/api/41/job/${jobId}/run`, {
      options: options || {},
    });

    res.status(200).json({
      message: 'Job triggered successfully',
      jobId,
      result: response.data,
    });
  } catch (err) {
    console.error('Error triggering Rundeck job:', err.response?.data || err.message);
    res.status(err.response?.status || 500).json({
      error: 'Failed to trigger job',
      details: err.response?.data || err.message,
    });
  }
});

// Endpoint: Get job execution status
app.get('/execution/:execId/status', async (req, res) => {
  const { execId } = req.params;

  try {
    const response = await rundeckClient.get(`/api/41/execution/${execId}`);
    res.status(200).json(response.data);
  } catch (err) {
    console.error('Error fetching execution status:', err.response?.data || err.message);
    res.status(err.response?.status || 500).json({
      error: 'Failed to fetch execution status',
      details: err.response?.data || err.message,
    });
  }
});

// Start server
app.listen(PORT, () => {
  console.log(`Rundeck MCP server listening on port ${PORT}`);
});
