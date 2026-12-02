import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { setTimeout as delay } from "node:timers/promises";
import { fileURLToPath } from "node:url";

const root = new URL("../", import.meta.url);
const backend = new URL("../backend/", root);
const windows = process.platform === "win32";
const python = fileURLToPath(new URL(
  windows ? ".venv/Scripts/python.exe" : ".venv/bin/python",
  backend,
));
const incidentsUrl = "http://127.0.0.1:8100/api/incidents";
const researchPreview = process.env.LANDSLIDE_RESEARCH_PREVIEW ?? "1";
let apiProcess;
let viteProcess;
let stopping = false;

async function checkApi() {
  let response;
  try {
    response = await fetch(incidentsUrl, { signal: AbortSignal.timeout(15000) });
  } catch (error) {
    if (error.cause?.code === "ECONNREFUSED") return false;
    throw new Error("Could not check FastAPI on port 8100. Check the backend terminal.");
  }
  if (!response.ok) {
    if (response.status === 404) {
      throw new Error("The backend on port 8100 is outdated: /api/incidents is missing. Restart that backend, then run npm.cmd run dev again.");
    }
    throw new Error("Port 8100 responded, but the incident API returned HTTP " + response.status + ". Check the backend terminal.");
  }
  const payload = await response.json();
  if (!payload.featureAvailability?.incidentEnrichmentConfigured && (process.env.EARTH_ENGINE_PROJECT ?? "fyplandslide")) {
    throw new Error("The running backend has no incident enrichment project configured. Stop it and restart npm.cmd run dev to load EARTH_ENGINE_PROJECT.");
  }
  if (!Array.isArray(payload.incidents) || !Array.isArray(payload.pendingUpdates)) {
    throw new Error("Port 8100 is serving a different or outdated API. Stop that server and run npm.cmd run dev again.");
  }
  if (researchPreview === "1" && !payload.featureAvailability?.researchPreviewAccess) {
    throw new Error("The running backend has research access disabled or outdated status fields. Stop it and restart npm.cmd run dev to load the local research configuration.");
  }
  return true;
}

function stop(code) {
  if (stopping) return;
  stopping = true;
  process.exitCode = code;
  viteProcess?.kill();
  if (apiProcess?.pid && windows && apiProcess.exitCode === null) {
    // The Windows virtual-environment launcher starts a child Python process.
    spawn("taskkill.exe", ["/PID", String(apiProcess.pid), "/T", "/F"], {
      stdio: "ignore",
      windowsHide: true,
    }).on("error", () => apiProcess.kill());
  } else {
    apiProcess?.kill();
  }
}

process.on("SIGINT", () => stop(130));
process.on("SIGTERM", () => stop(143));

try {
  if (!(await checkApi()) && !stopping) {
    if (!existsSync(python)) {
      throw new Error("Set up app/backend/.venv first. See app/IMPLEMENTATION_CHANGELOG.md.");
    }
    apiProcess = spawn(python, ["-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8100"], {
      cwd: backend,
      env: {...process.env, EARTH_ENGINE_PROJECT: process.env.EARTH_ENGINE_PROJECT ?? "fyplandslide", LANDSLIDE_RESEARCH_PREVIEW: researchPreview, CLOUD_REFRESH_URL: process.env.CLOUD_REFRESH_URL ?? "https://landslide-collector-test.limtzejiun.workers.dev"},
      stdio: ["ignore", "inherit", "inherit"],
    });
    apiProcess.on("error", (error) => {
      console.error("FastAPI could not start:", error.message);
      stop(1);
    });
    apiProcess.on("exit", () => {
      if (!stopping) console.error("FastAPI stopped. See the backend log above.");
      stop(1);
    });
    const deadline = Date.now() + 10_000;
    while (!stopping && !(await checkApi())) {
      if (Date.now() >= deadline) throw new Error("FastAPI did not become ready on port 8100.");
      await delay(200);
    }
  } else if (!stopping) console.log("Using the running dashboard API on port 8100.");
  if (!stopping) {
    viteProcess = spawn(process.execPath, [
      fileURLToPath(new URL("node_modules/vite/bin/vite.js", root)),
      "--host", "127.0.0.1", ...process.argv.slice(2),
    ], { cwd: root, stdio: "inherit" });
    viteProcess.on("error", (error) => {
      console.error("Vite could not start:", error.message);
      stop(1);
    });
    viteProcess.on("exit", (code) => stop(code ?? 1));
  }
} catch (error) {
  console.error(error.message);
  stop(1);
}
