import { defineConfig } from '@playwright/test';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
const storage=mkdtempSync(join(tmpdir(),'nq-replay-e2e-'));
export default defineConfig({
  testDir:'./tests/browser',timeout:60000,workers:1,
  use:{baseURL:'http://127.0.0.1:8766',viewport:{width:1440,height:1100},screenshot:'only-on-failure'},
  webServer:{command:'python3 backend/server.py',url:'http://127.0.0.1:8766/api/config',reuseExistingServer:false,env:{PORT:'8766',NQ_STORAGE_DIR:storage},timeout:30000},
});
