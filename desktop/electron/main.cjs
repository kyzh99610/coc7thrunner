const { app, BrowserWindow, dialog } = require("electron");
const childProcess = require("child_process");
const fs = require("fs");
const http = require("http");
const path = require("path");

app.disableHardwareAcceleration();

const REPO_ROOT = path.resolve(__dirname, "..", "..");
const DEFAULT_HOST = process.env.COC_RUNNER_ELECTRON_HOST || "127.0.0.1";
const DEFAULT_PORT = Number.parseInt(
  process.env.COC_RUNNER_ELECTRON_PORT || "8000",
  10,
);
const STARTUP_TIMEOUT_MS = 30000;
const SMOKE_TIMEOUT_MS = 60000;
const REAL_LLM_SMOKE_TIMEOUT_MS = 240000;
const RECOVERY_CLICK_THROUGH_SMOKE_TIMEOUT_MS = 180000;
const OLLAMA_LIVE_BETA_TIMEOUT_FLOOR_SECONDS = 20.0;
const WINDOW_TITLE = "CoC Runner - Supervised Review Shell";
const REACT_SHELL_LIVE_BETA_PATH = "/app/experimental-ai-demo/react-shell";
const DEFAULT_PROTECTIVE_ABORT_SCENARIO_TEMPLATE = "whispering_guesthouse";
const DEFAULT_LAUNCHER_DEMO_DB = path.join(
  REPO_ROOT,
  "build-artifacts",
  "local-launcher",
  "coc_runner-launcher-demo.db",
);

let ownedServiceProcess = null;
let ownedServiceLogs = [];
let stopPromise = null;
let shuttingDown = false;
let stoppingForQuit = false;

function parseCliArgs(argv) {
  const options = {
    smokeMode: false,
    smokeOutputPath: "",
    smokeScreenshotPath: "",
    smokeTargetUrl: "",
    smokeReadyText: "",
    smokeRecoveryClickThrough: false,
    smokeProtectiveAbort: false,
    smokeProtectiveAbortProfile: "",
    smokeRealReadyRecovery: false,
    host: DEFAULT_HOST,
    port: Number.isFinite(DEFAULT_PORT) ? DEFAULT_PORT : 8000,
    servicePython: process.env.COC_RUNNER_ELECTRON_SERVICE_PYTHON || "",
    scenarioTemplate: "",
  };
  for (let index = 0; index < argv.length; index += 1) {
    const current = argv[index];
    if (current === "--smoke-json") {
      options.smokeMode = true;
      const next = argv[index + 1];
      if (next && !next.startsWith("--")) {
        options.smokeOutputPath = next;
        index += 1;
      }
      continue;
    }
    if (current === "--smoke-screenshot-file") {
      options.smokeMode = true;
      const next = argv[index + 1];
      if (next && !next.startsWith("--")) {
        options.smokeScreenshotPath = next;
        index += 1;
      }
      continue;
    }
    if (current === "--smoke-target-url") {
      options.smokeMode = true;
      options.smokeTargetUrl = argv[index + 1] || options.smokeTargetUrl;
      index += 1;
      continue;
    }
    if (current === "--smoke-ready-text") {
      options.smokeReadyText = argv[index + 1] || options.smokeReadyText;
      index += 1;
      continue;
    }
    if (current === "--smoke-recovery-click-through") {
      options.smokeRecoveryClickThrough = true;
      continue;
    }
    if (current === "--smoke-protective-abort") {
      options.smokeMode = true;
      options.smokeRecoveryClickThrough = true;
      options.smokeProtectiveAbort = true;
      if (!options.smokeProtectiveAbortProfile) {
        options.smokeProtectiveAbortProfile = "fresh-restart";
      }
      continue;
    }
    if (current === "--smoke-protective-abort-continuation") {
      options.smokeMode = true;
      options.smokeRecoveryClickThrough = true;
      options.smokeProtectiveAbort = true;
      options.smokeProtectiveAbortProfile = "continuation";
      continue;
    }
    if (current === "--smoke-real-ollama-ready-recovery") {
      options.smokeMode = true;
      options.smokeRecoveryClickThrough = true;
      options.smokeRealReadyRecovery = true;
      continue;
    }
    if (current === "--host") {
      options.host = argv[index + 1] || options.host;
      index += 1;
      continue;
    }
    if (current === "--port") {
      const parsedPort = Number.parseInt(argv[index + 1] || "", 10);
      if (Number.isFinite(parsedPort) && parsedPort > 0) {
        options.port = parsedPort;
      }
      index += 1;
      continue;
    }
    if (current === "--service-python") {
      options.servicePython = argv[index + 1] || options.servicePython;
      index += 1;
      continue;
    }
    if (current === "--scenario-template") {
      options.scenarioTemplate = argv[index + 1] || options.scenarioTemplate;
      index += 1;
    }
  }
  if (options.smokeProtectiveAbort && !options.scenarioTemplate) {
    options.scenarioTemplate = DEFAULT_PROTECTIVE_ABORT_SCENARIO_TEMPLATE;
  }
  if (options.smokeRealReadyRecovery && !options.scenarioTemplate) {
    options.scenarioTemplate = DEFAULT_PROTECTIVE_ABORT_SCENARIO_TEMPLATE;
  }
  return options;
}

function defaultServicePython() {
  if (process.platform === "win32") {
    return path.join(REPO_ROOT, ".venv", "Scripts", "python.exe");
  }
  return path.join(REPO_ROOT, ".venv", "bin", "python");
}

function buildHealthUrl(host, port) {
  return `http://${host}:${port}/healthz`;
}

function buildLiveBetaUrl(host, port, scenarioTemplate) {
  const params = new URLSearchParams({
    demo_boot: "1",
    fresh: "1",
    live_beta: "1",
  });
  if (scenarioTemplate) {
    params.set("scenario_template", scenarioTemplate);
  }
  return `http://${host}:${port}${REACT_SHELL_LIVE_BETA_PATH}?${params.toString()}`;
}

function buildSmokeTargetUrl(options) {
  if (!options.smokeTargetUrl) {
    return buildLiveBetaUrl(
      options.host,
      options.port,
      options.scenarioTemplate,
    );
  }
  const baseUrl = `http://${options.host}:${options.port}`;
  const parsed = new URL(options.smokeTargetUrl, baseUrl);
  const allowedHosts = new Set([
    options.host,
    "127.0.0.1",
    "localhost",
    "[::1]",
  ]);
  if (parsed.protocol !== "http:" || !allowedHosts.has(parsed.hostname)) {
    throw new Error("Electron smoke target URL must be a local HTTP URL.");
  }
  return parsed.toString();
}

function smokeAllowsLocalLLM() {
  return process.env.COC_RUNNER_ELECTRON_SMOKE_ALLOW_LOCAL_LLM === "1";
}

function describeRecoveryClickThroughProfile(options) {
  if (options.smokeRealReadyRecovery) {
    return "real-ollama-ready";
  }
  if (options.smokeProtectiveAbort) {
    return options.smokeProtectiveAbortProfile === "continuation"
      ? "protective-abort-continuation"
      : "protective-abort";
  }
  return "default";
}

function targetsProductionDatabase(dbUrl) {
  const normalized = String(dbUrl || "").replace(/\\/g, "/").toLowerCase();
  const productionPath = path
    .join(REPO_ROOT, "data", "coc_runner.db")
    .replace(/\\/g, "/")
    .toLowerCase();
  return (
    normalized.includes("/data/coc_runner.db") ||
    normalized.includes(productionPath)
  );
}

function buildServiceEnv({
  smokeMode,
  smokeProtectiveAbort,
  smokeProtectiveAbortProfile,
  smokeRealReadyRecovery,
  scenarioTemplate,
}) {
  const env = { ...process.env };
  const srcPath = path.join(REPO_ROOT, "src");
  env.PYTHONPATH = env.PYTHONPATH
    ? `${srcPath}${path.delimiter}${env.PYTHONPATH}`
    : srcPath;
  const tmpRoot = path.join(REPO_ROOT, ".tmp");
  fs.mkdirSync(tmpRoot, { recursive: true });
  env.TMP = tmpRoot;
  env.TEMP = tmpRoot;
  if (smokeMode) {
    const smokeDbPath = path.join(tmpRoot, `electron-smoke-${process.pid}.db`);
    if (!env.COC_RUNNER_DB_URL) {
      env.COC_RUNNER_DB_URL = `sqlite:///${smokeDbPath.replace(/\\/g, "/")}`;
    }
    if (!smokeAllowsLocalLLM()) {
      env.COC_RUNNER_LOCAL_LLM_ENABLED = "0";
    }
  } else if (!env.COC_RUNNER_DB_URL) {
    fs.mkdirSync(path.dirname(DEFAULT_LAUNCHER_DEMO_DB), { recursive: true });
    env.COC_RUNNER_DB_URL = `sqlite:///${DEFAULT_LAUNCHER_DEMO_DB.replace(/\\/g, "/")}`;
  }
  if (targetsProductionDatabase(env.COC_RUNNER_DB_URL)) {
    throw new Error(
      "Electron demo refuses to use data/coc_runner.db; configure an isolated dev/test DB.",
    );
  }
  if (smokeProtectiveAbort) {
    env.COC_RUNNER_ELECTRON_SMOKE_ALLOW_LOCAL_LLM = "1";
    env.COC_RUNNER_ELECTRON_SMOKE_PROTECTIVE_ABORT = "1";
    if (smokeProtectiveAbortProfile) {
      env.COC_RUNNER_ELECTRON_SMOKE_PROTECTIVE_ABORT_PROFILE =
        smokeProtectiveAbortProfile;
    }
    env.COC_RUNNER_LOCAL_LLM_ENABLED = "1";
    env.COC_RUNNER_LOCAL_LLM_PROVIDER =
      env.COC_RUNNER_LOCAL_LLM_PROVIDER || "ollama";
  }
  if (smokeRealReadyRecovery) {
    env.COC_RUNNER_ELECTRON_SMOKE_ALLOW_LOCAL_LLM = "1";
    env.COC_RUNNER_ELECTRON_SMOKE_REAL_READY_RECOVERY = "1";
    if (scenarioTemplate) {
      env.COC_RUNNER_ELECTRON_SMOKE_REAL_READY_SCENARIO_TEMPLATE =
        scenarioTemplate;
    }
    env.COC_RUNNER_LOCAL_LLM_ENABLED = "1";
    env.COC_RUNNER_LOCAL_LLM_PROVIDER =
      env.COC_RUNNER_LOCAL_LLM_PROVIDER || "ollama";
    if (
      env.COC_RUNNER_LOCAL_LLM_PROVIDER === "ollama" &&
      !env.COC_RUNNER_LOCAL_LLM_BASE_URL
    ) {
      env.COC_RUNNER_LOCAL_LLM_BASE_URL = "http://127.0.0.1:11434";
    }
  }
  if (
    env.COC_RUNNER_LOCAL_LLM_ENABLED === "1" &&
    env.COC_RUNNER_LOCAL_LLM_PROVIDER === "ollama" &&
    !env.COC_RUNNER_LOCAL_LLM_TIMEOUT_SECONDS
  ) {
    env.COC_RUNNER_LOCAL_LLM_TIMEOUT_SECONDS = String(
      OLLAMA_LIVE_BETA_TIMEOUT_FLOOR_SECONDS,
    );
  }
  return env;
}

function buildServiceCommand(servicePython, host, port) {
  return [
    servicePython,
    "-m",
    "uvicorn",
    "coc_runner.main:create_app",
    "--factory",
    "--host",
    host,
    "--port",
    String(port),
  ];
}

function emitSmokePayload(payload, outputPath) {
  const payloadText = JSON.stringify(payload);
  if (outputPath) {
    fs.mkdirSync(path.dirname(outputPath), { recursive: true });
    fs.writeFileSync(outputPath, payloadText, "utf-8");
  }
  process.stdout.write(`${payloadText}\n`);
}

async function captureSmokeScreenshot(windowRef, outputPath) {
  const emptyResult = {
    screenshot_captured: false,
    screenshot_path: "",
    screenshot_width: 0,
    screenshot_height: 0,
    screenshot_size_bytes: 0,
    screenshot_error: "",
  };
  if (!outputPath) {
    return emptyResult;
  }
  try {
    const resolvedPath = path.resolve(outputPath);
    fs.mkdirSync(path.dirname(resolvedPath), { recursive: true });
    if (!windowRef.isDestroyed()) {
      windowRef.setContentSize(1280, 720);
      await new Promise((resolve) => setTimeout(resolve, 100));
    }
    const screenshot = await windowRef.webContents.capturePage();
    const screenshotSize = screenshot.getSize();
    const normalizedScreenshot =
      screenshotSize.width === 1280 && screenshotSize.height === 720
        ? screenshot
        : screenshot.resize({ width: 1280, height: 720, quality: "best" });
    const png = normalizedScreenshot.toPNG();
    fs.writeFileSync(resolvedPath, png);
    const size = normalizedScreenshot.getSize();
    return {
      screenshot_captured: true,
      screenshot_path: resolvedPath,
      screenshot_width: size.width,
      screenshot_height: size.height,
      screenshot_size_bytes: png.length,
      screenshot_error: "",
    };
  } catch (error) {
    return {
      ...emptyResult,
      screenshot_path: path.resolve(outputPath),
      screenshot_error: error instanceof Error ? error.message : String(error),
    };
  }
}

function buildReadyRecoveryPostClearanceContinuationRehitVerifier({
  workflowResult = null,
  workflowProgress = null,
  latestInspection = null,
  lastError = "",
}) {
  const workflow = workflowResult || workflowProgress || null;
  const stages = workflow && workflow.stages ? workflow.stages : {};
  const details = workflow && workflow.details ? workflow.details : {};
  const inspection =
    (workflow && (workflow.finalInspection || workflow.inspection)) ||
    latestInspection ||
    null;
  const clearedRecoverySeen =
    details.post_follow_through_pending_clearance_transition_kind ===
    "cleared:recovery-lane";
  const postClearanceFollowThroughSeen = Boolean(
    stages.post_clearance_follow_through_result_seen,
  );
  const continuationBoundarySeen =
    Boolean(stages.post_clearance_continuation_ready) ||
    (details.post_clearance_follow_through_result_kind === "recovery-lane" &&
      inspection &&
      inspection.recoveryLaneVisible &&
      inspection.recoveryOutcomeActive &&
      inspection.recoveryOutcomeLabel === "已进入下一段" &&
      inspection.primaryActionKey === "continue" &&
      inspection.primaryActionLabel.includes("继续下一段 bounded batch"));
  const continuationActionClicked = Boolean(
    stages.post_clearance_continuation_clicked,
  );
  const continuationResultSeen = Boolean(
    stages.post_clearance_continuation_result_seen,
  );
  let missKind = "";
  if (!continuationBoundarySeen) {
  if (String(lastError || "").includes("supervised review shell 页面")) {
      missKind = "miss:browser-timeout";
    } else if (!clearedRecoverySeen) {
      const finalResultKind = details.final_result_kind || "";
      if (finalResultKind.startsWith("ending:")) {
        missKind = `miss:early-${finalResultKind}`;
      } else if (finalResultKind === "recovery-lane") {
        const recoveryLabel =
          (inspection && inspection.recoveryOutcomeLabel) ||
          (inspection && inspection.recoveryBlockerLabel) ||
          "";
        missKind = recoveryLabel
          ? `miss:recovery-boundary:${recoveryLabel}`
          : "miss:recovery-boundary";
      } else if (inspection && inspection.pendingActionKey) {
        missKind = `miss:pending:${inspection.pendingActionKey}`;
      } else {
        missKind = "miss:pre-clearance";
      }
    } else if (!postClearanceFollowThroughSeen) {
      const recoveryLabel =
        (inspection && inspection.recoveryOutcomeLabel) || "";
      missKind = recoveryLabel
        ? `miss:cleared-recovery:${recoveryLabel}`
        : "miss:cleared-recovery-no-follow-through";
    } else {
      const postClearanceKind =
        details.post_clearance_follow_through_result_kind || "";
      const recoveryLabel =
        (inspection && inspection.recoveryOutcomeLabel) || "";
      missKind = postClearanceKind
        ? `miss:post-clearance-result:${postClearanceKind}`
        : recoveryLabel
          ? `miss:post-clearance-boundary:${recoveryLabel}`
          : "miss:post-clearance-boundary";
    }
  } else if (!continuationActionClicked) {
    missKind = "miss:continuation-click";
  } else if (!continuationResultSeen) {
    missKind = "miss:continuation-result";
  }
  return {
    target_branch_kind: "cleared:recovery-lane -> 已进入下一段 -> continue",
    target_branch_hit: continuationBoundarySeen,
    re_hit_verdict: continuationBoundarySeen ? "hit" : "miss",
    cleared_recovery_seen: clearedRecoverySeen,
    post_clearance_follow_through_seen: postClearanceFollowThroughSeen,
    continuation_boundary_seen: continuationBoundarySeen,
    continuation_action_seen: continuationBoundarySeen,
    continuation_action_clicked: continuationActionClicked,
    continuation_result_seen: continuationResultSeen,
    branch_result_kind:
      details.post_clearance_continuation_result_kind ||
      details.post_clearance_follow_through_result_kind ||
      details.post_follow_through_pending_clearance_result_kind ||
      details.final_result_kind ||
      "",
    branch_persistence_kind:
      details.post_clearance_continuation_persistence_kind || "",
    observed_recovery_outcome_label:
      (inspection && inspection.recoveryOutcomeLabel) || "",
    observed_primary_action_key:
      (inspection && inspection.primaryActionKey) || "",
    observed_primary_action_label:
      (inspection && inspection.primaryActionLabel) || "",
    observed_ending_label:
      (inspection && inspection.currentEndingLabel) || "",
    observed_session_loop_label:
      (inspection && inspection.currentSessionLoopLabel) || "",
    miss_kind: missKind,
    last_error: lastError || "",
  };
}

function buildReadyRecoveryPostClearanceContinuationPendingVerifier({
  workflowResult = null,
  workflowProgress = null,
  latestInspection = null,
  lastError = "",
}) {
  const rehitVerifier = buildReadyRecoveryPostClearanceContinuationRehitVerifier({
    workflowResult,
    workflowProgress,
    latestInspection,
    lastError,
  });
  const workflow = workflowResult || workflowProgress || null;
  const stages = workflow && workflow.stages ? workflow.stages : {};
  const details = workflow && workflow.details ? workflow.details : {};
  const inspection =
    (workflow && (workflow.finalInspection || workflow.inspection)) ||
    latestInspection ||
    null;
  const pendingResultKind = rehitVerifier.target_branch_hit
    ? details.post_clearance_continuation_result_kind || ""
    : "";
  const pendingPersistenceKind =
    rehitVerifier.target_branch_hit
      ? details.post_clearance_continuation_persistence_kind || ""
      : "";
  const continuationPendingSeen =
    Boolean(stages.post_clearance_continuation_pending_seen) ||
    (rehitVerifier.target_branch_hit && pendingResultKind.startsWith("pending:"));
  const continuationResultSeen =
    Boolean(stages.post_clearance_continuation_result_seen) ||
    (rehitVerifier.target_branch_hit && Boolean(pendingResultKind));
  const settledOrBoundarySeen =
    pendingPersistenceKind === "settled-or-boundary" ||
    (rehitVerifier.target_branch_hit &&
      continuationResultSeen &&
      Boolean(pendingResultKind) &&
      !pendingResultKind.startsWith("pending:"));
  let pendingStateVerdict = "";
  if (!rehitVerifier.target_branch_hit) {
    pendingStateVerdict = "branch-miss";
  } else if (settledOrBoundarySeen) {
    pendingStateVerdict = "settled-or-boundary";
  } else if (pendingPersistenceKind === "pending-progressing") {
    pendingStateVerdict = "pending-progressing";
  } else if (pendingPersistenceKind === "pending-stalled") {
    pendingStateVerdict = "pending-stalled";
  } else if (pendingResultKind.startsWith("pending:")) {
    pendingStateVerdict = "pending-unclassified";
  } else if (continuationPendingSeen && !continuationResultSeen) {
    pendingStateVerdict = "pending-observed-no-result";
  } else if (continuationResultSeen) {
    pendingStateVerdict = "result-without-persistence";
  } else if (lastError) {
    pendingStateVerdict = "error";
  } else {
    pendingStateVerdict = "unknown";
  }
  return {
    target_branch_kind: rehitVerifier.target_branch_kind,
    target_branch_hit: rehitVerifier.target_branch_hit,
    re_hit_verdict: rehitVerifier.re_hit_verdict,
    continuation_pending_seen: continuationPendingSeen,
    continuation_result_seen: continuationResultSeen,
    pending_state_verdict: pendingStateVerdict,
    pending_result_kind: pendingResultKind,
    pending_persistence_kind: pendingPersistenceKind,
    settled_or_boundary_seen: settledOrBoundarySeen,
    observed_recovery_outcome_label:
      (inspection && inspection.recoveryOutcomeLabel) || "",
    observed_pending_action_key:
      (inspection && inspection.pendingActionKey) || "",
    observed_primary_action_key:
      (inspection && inspection.primaryActionKey) || "",
    observed_primary_action_label:
      (inspection && inspection.primaryActionLabel) || "",
    observed_ending_label:
      (inspection && inspection.currentEndingLabel) || "",
    observed_session_loop_label:
      (inspection && inspection.currentSessionLoopLabel) || "",
    branch_miss_kind: rehitVerifier.miss_kind || "",
    last_error: lastError || "",
  };
}

function probeHealth(url, timeoutMs = 500) {
  return new Promise((resolve) => {
    const request = http.get(url, (response) => {
      response.resume();
      resolve(
        Boolean(response.statusCode) &&
          response.statusCode >= 200 &&
          response.statusCode < 500,
      );
    });
    request.setTimeout(timeoutMs, () => {
      request.destroy(new Error("health-timeout"));
    });
    request.on("error", () => resolve(false));
  });
}

async function waitForHealth(url, timeoutMs) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (await probeHealth(url)) {
      return true;
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  return false;
}

async function ensureLocalService(options) {
  const healthUrl = buildHealthUrl(options.host, options.port);
  if (await probeHealth(healthUrl)) {
    return {
      owned: false,
      healthUrl,
      servicePython: options.servicePython || defaultServicePython(),
    };
  }
  const servicePython = options.servicePython || defaultServicePython();
  const env = buildServiceEnv({
    smokeMode: options.smokeMode,
    smokeProtectiveAbort: options.smokeProtectiveAbort,
    smokeProtectiveAbortProfile: options.smokeProtectiveAbortProfile,
    smokeRealReadyRecovery: options.smokeRealReadyRecovery,
    scenarioTemplate: options.scenarioTemplate,
  });
  const command = buildServiceCommand(servicePython, options.host, options.port);
  ownedServiceLogs = [];
  ownedServiceProcess = childProcess.spawn(command[0], command.slice(1), {
    cwd: REPO_ROOT,
    env,
    stdio: ["ignore", "pipe", "pipe"],
    windowsHide: true,
  });
  const appendLogs = (chunk) => {
    const text = String(chunk || "").trim();
    if (!text) {
      return;
    }
    ownedServiceLogs.push(text);
    if (ownedServiceLogs.length > 40) {
      ownedServiceLogs = ownedServiceLogs.slice(-40);
    }
  };
  ownedServiceProcess.stdout.on("data", appendLogs);
  ownedServiceProcess.stderr.on("data", appendLogs);
  const ready = await waitForHealth(healthUrl, STARTUP_TIMEOUT_MS);
  if (!ready) {
    throw new Error(
      `Electron wrapper 未等到本地服务就绪：${healthUrl}\n${ownedServiceLogs.join("\n")}`.trim(),
    );
  }
  return {
    owned: true,
    healthUrl,
    servicePython,
  };
}

async function stopOwnedService() {
  if (stopPromise) {
    return stopPromise;
  }
  if (!ownedServiceProcess) {
    return Promise.resolve();
  }
  stopPromise = new Promise((resolve) => {
    const processRef = ownedServiceProcess;
    ownedServiceProcess = null;
    let settled = false;
    const finish = () => {
      if (settled) {
        return;
      }
      settled = true;
      resolve();
    };
    processRef.once("exit", finish);
    try {
      processRef.kill();
    } catch (_error) {
      finish();
      return;
    }
    setTimeout(() => {
      if (settled) {
        return;
      }
      try {
        processRef.kill("SIGKILL");
      } catch (_error) {
        finish();
      }
    }, 5000);
  });
  return stopPromise;
}

async function inspectLoadedPage(windowRef) {
  return windowRef.webContents.executeJavaScript(
    `
(() => {
  const html = document.documentElement.outerHTML;
  const reactSnapshot = window.__cocReactShellSnapshot || {};
  const recoverySmoke = window.__cocReactShellRecoverySmoke || {};
  return {
    title: document.title,
    reactShellReady: Boolean(window.__cocReactShellReady),
    sessionId: reactSnapshot.sessionId || "",
    hasPrimaryWorkspace: html.includes('id="experimental-react-shell-root"'),
    hasObserver: Boolean(reactSnapshot.hasObserver),
    hasSessionLoop: Boolean(reactSnapshot.hasSessionLoop),
    hasToken: Boolean(reactSnapshot.hasToken),
    serviceReady: Boolean(reactSnapshot.serviceReady),
    runtimeEnabled: Boolean(reactSnapshot.runtimeEnabled),
    livePlaythroughAllowed: Boolean(reactSnapshot.livePlaythroughAllowed),
    runtimeGateStatus: reactSnapshot.runtimeGateStatus || "",
    ollamaReady: Boolean(reactSnapshot.ollamaReady),
    notice: reactSnapshot.notice || "",
    shellError: reactSnapshot.error || "",
    recoveryLaneVisible: Boolean(recoverySmoke.recoveryLaneVisible),
    recoveryBlockerLabel: recoverySmoke.recoveryBlockerLabel || "",
    recoveryBlockerText: recoverySmoke.recoveryBlockerText || "",
    recoveryActionAvailable: Boolean(recoverySmoke.recoveryActionAvailable),
    recoveryActionLabel: recoverySmoke.recoveryActionLabel || "",
    recoveryHandoffActive: Boolean(recoverySmoke.recoveryHandoffActive),
    recoveryHandoffLabel: recoverySmoke.recoveryHandoffLabel || "",
    recoveryHandoffText: recoverySmoke.recoveryHandoffText || "",
    recoveryHandoffProvenanceText:
      recoverySmoke.recoveryHandoffProvenanceText || "",
    recoveryOutcomeActive: Boolean(recoverySmoke.recoveryOutcomeActive),
    recoveryOutcomeLabel: recoverySmoke.recoveryOutcomeLabel || "",
    recoveryOutcomeText: recoverySmoke.recoveryOutcomeText || "",
    recoveryFollowThroughActive: Boolean(recoverySmoke.recoveryFollowThroughActive),
    recoveryFollowThroughLabel: recoverySmoke.recoveryFollowThroughLabel || "",
    recoveryFollowThroughBreadcrumbText:
      recoverySmoke.recoveryFollowThroughBreadcrumbText || "",
    pendingActionKey: recoverySmoke.pendingActionKey || "",
    sessionLoopCanContinue: Boolean(recoverySmoke.sessionLoopCanContinue),
    currentSessionLoopLabel: recoverySmoke.currentSessionLoopLabel || "",
    currentEndingLabel: recoverySmoke.currentEndingLabel || "",
    primaryActionAvailable: Boolean(recoverySmoke.primaryActionAvailable),
    primaryActionKey: recoverySmoke.primaryActionKey || "",
    primaryActionLabel: recoverySmoke.primaryActionLabel || "",
    textPreview: document.body.innerText.slice(0, 4000),
  };
})()
    `,
    true,
  );
}

async function executeRecoverySmokeAction(windowRef, actionName) {
  return windowRef.webContents.executeJavaScript(
    `
(() => {
  const recoverySmoke = window.__cocReactShellRecoverySmoke || {};
  const fn = recoverySmoke[${JSON.stringify(actionName)}];
  if (typeof fn !== "function") {
    return false;
  }
  return Boolean(fn());
})()
    `,
    true,
  );
}

async function waitForRecoverySmokeState(windowRef, predicate, timeoutMs) {
  const deadline = Date.now() + timeoutMs;
  let lastInspection = null;
  while (Date.now() < deadline) {
    lastInspection = await inspectLoadedPage(windowRef);
    if (predicate(lastInspection)) {
      return {
        matched: true,
        inspection: lastInspection,
      };
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  return {
    matched: false,
    inspection: lastInspection,
  };
}

async function runRecoveryClickThroughSmoke(windowRef, timeoutMs, options = {}) {
  const expectProtectiveAbort = Boolean(options.expectProtectiveAbort);
  const expectContinuationBranch = Boolean(options.expectContinuationBranch);
  const expectReadyRuntime = Boolean(options.expectReadyRuntime);
  const deadline = Date.now() + timeoutMs;
  const stages = {
    protective_abort_detected: false,
    recovery_action_ready: false,
    recovery_action_clicked: false,
    recovery_handoff_seen: false,
    recovery_outcome_seen: false,
    continuation_follow_through_ready: false,
    follow_through_clicked: false,
    follow_through_carry_over_seen: false,
    post_follow_through_outcome_seen: false,
    post_follow_through_settled_seen: false,
    post_follow_through_pending_progress_seen: false,
    post_follow_through_pending_stalled_seen: false,
    post_follow_through_pending_clearance_seen: false,
    post_follow_through_pending_clearance_progress_seen: false,
    post_follow_through_pending_clearance_stalled_seen: false,
    post_clearance_follow_through_ready: false,
    post_clearance_follow_through_clicked: false,
    post_clearance_follow_through_pending_seen: false,
    post_clearance_follow_through_result_seen: false,
    post_clearance_continuation_ready: false,
    post_clearance_continuation_clicked: false,
    post_clearance_continuation_pending_seen: false,
    post_clearance_continuation_result_seen: false,
    real_ready_continuation_chain_ready: false,
    real_ready_continuation_clicked: false,
    real_ready_continuation_pending_seen: false,
    real_ready_continuation_result_seen: false,
    real_ready_multi_hop_completed: false,
    real_ready_multi_hop_boundary_seen: false,
    real_ready_explicit_result_seen: false,
    real_ready_terminal_follow_through_ready: false,
    real_ready_terminal_follow_through_clicked: false,
    real_ready_terminal_follow_through_pending_seen: false,
    real_ready_terminal_follow_through_result_seen: false,
    real_ready_restarted_run_reentry_ready: false,
    real_ready_restarted_run_reentry_clicked: false,
    real_ready_restarted_run_reentry_pending_seen: false,
    real_ready_restarted_run_reentry_result_seen: false,
    real_ready_second_cycle_boundary_ready: false,
    real_ready_second_cycle_boundary_clicked: false,
    real_ready_second_cycle_boundary_pending_seen: false,
    real_ready_second_cycle_boundary_result_seen: false,
    real_ready_third_session_reentry_ready: false,
    real_ready_third_session_reentry_clicked: false,
    real_ready_third_session_reentry_pending_seen: false,
    real_ready_third_session_reentry_result_seen: false,
    real_ready_third_session_multi_hop_ready: false,
    real_ready_third_session_multi_hop_clicked: false,
    real_ready_third_session_multi_hop_pending_seen: false,
    real_ready_third_session_multi_hop_result_seen: false,
    real_ready_third_session_multi_hop_boundary_seen: false,
  };
  const details = {
    initial_blocker_label: "",
    initial_blocker_text: "",
    recovery_action_label: "",
    first_handoff_label: "",
    first_outcome_label: "",
    follow_through_label: "",
    follow_through_breadcrumb_text: "",
    carry_over_text: "",
    post_follow_through_outcome_label: "",
    post_follow_through_settled_label: "",
    post_follow_through_settled_notice: "",
    post_follow_through_settled_result_kind: "",
    post_follow_through_pending_probe_label: "",
    post_follow_through_pending_probe_notice: "",
    post_follow_through_pending_probe_result_kind: "",
    post_follow_through_pending_probe_persistence_kind: "",
    post_follow_through_pending_clearance_label: "",
    post_follow_through_pending_clearance_notice: "",
    post_follow_through_pending_clearance_result_kind: "",
    post_follow_through_pending_clearance_transition_kind: "",
    post_clearance_follow_through_label: "",
    post_clearance_follow_through_pending_label: "",
    post_clearance_follow_through_notice: "",
    post_clearance_follow_through_session_id: "",
    post_clearance_follow_through_result_kind: "",
    post_clearance_continuation_label: "",
    post_clearance_continuation_pending_label: "",
    post_clearance_continuation_notice: "",
    post_clearance_continuation_session_id: "",
    post_clearance_continuation_result_kind: "",
    post_clearance_continuation_persistence_kind: "",
    continuation_branch_expected: expectContinuationBranch,
    ready_runtime_expected: expectReadyRuntime,
    initial_session_id: "",
    post_follow_through_session_id: "",
    ready_recovery_attempts: 0,
    initial_notice: "",
    continuation_pending_label: "",
    post_continue_notice: "",
    post_continue_primary_action_label: "",
    ready_continuation_hops_completed: 0,
    second_hop_pending_label: "",
    second_hop_notice: "",
    final_result_kind: "",
    final_ending_label: "",
    final_session_loop_label: "",
    terminal_follow_through_label: "",
    terminal_follow_through_pending_label: "",
    terminal_follow_through_notice: "",
    terminal_follow_through_session_id: "",
    terminal_follow_through_result_kind: "",
    restarted_run_reentry_session_id: "",
    restarted_run_reentry_label: "",
    restarted_run_reentry_pending_label: "",
    restarted_run_reentry_notice: "",
    restarted_run_reentry_result_kind: "",
    second_cycle_boundary_label: "",
    second_cycle_boundary_pending_label: "",
    second_cycle_boundary_notice: "",
    second_cycle_boundary_session_id: "",
    second_cycle_boundary_result_kind: "",
    third_session_reentry_session_id: "",
    third_session_reentry_label: "",
    third_session_reentry_pending_label: "",
    third_session_reentry_notice: "",
    third_session_reentry_result_kind: "",
    third_session_multi_hop_label: "",
    third_session_multi_hop_pending_label: "",
    third_session_multi_hop_notice: "",
    third_session_multi_hop_result_kind: "",
  };
  const publishProgress = (inspection = null) => {
    if (typeof options.onProgress === "function") {
      options.onProgress({
        stages: { ...stages },
        details: { ...details },
        inspection,
      });
    }
  };
  const remainingMs = () => Math.max(1000, deadline - Date.now());
  const recoveryReadyPredicate = (inspection) =>
    inspection.recoveryLaneVisible &&
    inspection.recoveryActionAvailable &&
    !inspection.recoveryHandoffActive &&
    !inspection.recoveryOutcomeActive &&
    (!expectReadyRuntime ||
      (inspection.runtimeGateStatus === "ready" &&
        inspection.runtimeEnabled &&
        inspection.livePlaythroughAllowed &&
        inspection.ollamaReady)) &&
    (!expectProtectiveAbort ||
      inspection.recoveryBlockerLabel === "保护性中止" ||
      inspection.recoveryBlockerText.includes("keeper-only"));
  const readyPrimaryActionPredicate = (inspection) =>
    expectReadyRuntime &&
    !inspection.recoveryLaneVisible &&
    inspection.primaryActionAvailable &&
    inspection.runtimeGateStatus === "ready" &&
    inspection.runtimeEnabled &&
    inspection.livePlaythroughAllowed &&
    inspection.ollamaReady;
  const readyContinuationPrimaryActionPredicate = (inspection) =>
    readyPrimaryActionPredicate(inspection) &&
    inspection.primaryActionKey === "continue";
  const readyTerminalFollowThroughPredicate = (inspection) =>
    expectReadyRuntime &&
    Boolean(inspection.currentEndingLabel) &&
    inspection.primaryActionAvailable &&
    inspection.primaryActionLabel.includes("重新 fresh 启动");
  const maxReadyRecoveryAttempts = expectReadyRuntime ? 2 : 0;
  const maxReadyContinuationHops = expectReadyRuntime ? 2 : 0;
  const classifyReadyContinuationResult = (inspection) => {
    if (inspection.recoveryLaneVisible) {
      return "recovery-lane";
    }
    if (inspection.recoveryOutcomeActive) {
      return "recovery-outcome";
    }
    if (inspection.sessionLoopCanContinue && inspection.primaryActionKey === "continue") {
      return "continuation-ready";
    }
    if (inspection.currentEndingLabel) {
      return `ending:${inspection.currentEndingLabel}`;
    }
    if (inspection.primaryActionAvailable) {
      return `next-action:${inspection.primaryActionKey || inspection.primaryActionLabel || "available"}`;
    }
    return "unknown";
  };
  const classifyReadyRecoveryPendingResult = (inspection) => {
    if (expectReadyRuntime && inspection.pendingActionKey) {
      return `pending:${inspection.pendingActionKey}`;
    }
    return classifyReadyContinuationResult(inspection);
  };
  const runRecoveryLaneClickThroughFlow = async (initialInspection) => {
    const readyRecoveryFollowThroughPending = (inspection) =>
      expectReadyRuntime &&
      !inspection.recoveryLaneVisible &&
      inspection.pendingActionKey === "continue" &&
      inspection.primaryActionLabel.includes("继续下一段 bounded batch");
    const readyRecoveryFollowThroughConverged = (inspection) =>
      expectReadyRuntime &&
      inspection.recoveryOutcomeActive &&
      !inspection.recoveryHandoffActive &&
      inspection.recoveryOutcomeLabel === "已进入下一段" &&
      (Boolean(inspection.recoveryFollowThroughBreadcrumbText) ||
        inspection.recoveryFollowThroughActive ||
        inspection.sessionLoopCanContinue ||
        inspection.primaryActionKey === "continue" ||
        inspection.recoveryLaneVisible);
    const recoveryFollowThroughCarryOverPredicate = (inspection) =>
      (inspection.recoveryHandoffActive &&
        Boolean(inspection.recoveryHandoffProvenanceText)) ||
      (expectContinuationBranch &&
        inspection.recoveryOutcomeActive &&
        !inspection.recoveryHandoffActive &&
        inspection.recoveryOutcomeLabel !== details.first_outcome_label &&
        Boolean(inspection.recoveryFollowThroughBreadcrumbText)) ||
      (expectReadyRuntime &&
        Boolean(followThroughSessionId) &&
        inspection.sessionId !== followThroughSessionId &&
        inspection.recoveryOutcomeActive &&
        !inspection.recoveryHandoffActive &&
        Boolean(inspection.recoveryFollowThroughBreadcrumbText)) ||
      readyRecoveryFollowThroughPending(inspection) ||
      readyRecoveryFollowThroughConverged(inspection);
    const readyRecoveryFollowThroughSettled = (
      inspection,
      pendingInspection,
    ) =>
      expectReadyRuntime &&
      inspection.pendingActionKey === "" &&
      (inspection.sessionId !== (pendingInspection.sessionId || "") ||
        inspection.notice !== (pendingInspection.notice || "") ||
        inspection.recoveryLaneVisible ||
        inspection.recoveryOutcomeActive ||
        inspection.primaryActionAvailable ||
        inspection.primaryActionKey !== (pendingInspection.primaryActionKey || "") ||
        inspection.primaryActionLabel !==
          (pendingInspection.primaryActionLabel || ""));
    const readyRecoveryFollowThroughBoundary = (
      inspection,
      pendingInspection,
    ) =>
      expectReadyRuntime &&
      (inspection.recoveryLaneVisible ||
        inspection.recoveryOutcomeActive ||
        inspection.sessionId !== (pendingInspection.sessionId || "") ||
        inspection.notice !== (pendingInspection.notice || "") ||
        inspection.currentEndingLabel !==
          (pendingInspection.currentEndingLabel || "") ||
        inspection.currentSessionLoopLabel !==
          (pendingInspection.currentSessionLoopLabel || ""));
    const readyRecoveryFollowThroughPendingProgressing = (
      inspection,
      pendingInspection,
    ) =>
      expectReadyRuntime &&
      readyRecoveryFollowThroughPending(inspection) &&
      (inspection.sessionId !== (pendingInspection.sessionId || "") ||
        inspection.notice !== (pendingInspection.notice || "") ||
        inspection.currentEndingLabel !==
          (pendingInspection.currentEndingLabel || "") ||
        inspection.currentSessionLoopLabel !==
          (pendingInspection.currentSessionLoopLabel || ""));
    const classifyReadyRecoveryFollowThroughPendingProbe = (
      inspection,
      pendingInspection,
      sawPendingProgress,
    ) => {
      if (
        readyRecoveryFollowThroughSettled(inspection, pendingInspection) ||
        readyRecoveryFollowThroughBoundary(inspection, pendingInspection)
      ) {
        return "settled-or-boundary";
      }
      if (readyRecoveryFollowThroughPending(inspection)) {
        return sawPendingProgress ? "pending-progressing" : "pending-stalled";
      }
      return "unknown";
    };
    const readyRecoveryFollowThroughPendingClearance = (
      inspection,
      pendingInspection,
    ) =>
      expectReadyRuntime &&
      inspection.pendingActionKey === "" &&
      (inspection.sessionId !== (pendingInspection.sessionId || "") ||
        inspection.notice !== (pendingInspection.notice || "") ||
        inspection.recoveryLaneVisible ||
        inspection.recoveryOutcomeActive ||
        inspection.currentEndingLabel !==
          (pendingInspection.currentEndingLabel || "") ||
        inspection.currentSessionLoopLabel !==
          (pendingInspection.currentSessionLoopLabel || "") ||
        inspection.primaryActionAvailable ||
        inspection.primaryActionKey !== (pendingInspection.primaryActionKey || "") ||
        inspection.primaryActionLabel !==
          (pendingInspection.primaryActionLabel || ""));
    const classifyReadyRecoveryFollowThroughPendingClearance = (
      inspection,
      pendingInspection,
      sawPendingProgress,
    ) => {
      if (
        readyRecoveryFollowThroughPendingClearance(inspection, pendingInspection)
      ) {
        return `cleared:${classifyReadyContinuationResult(inspection)}`;
      }
      if (readyRecoveryFollowThroughPending(inspection)) {
        return sawPendingProgress
          ? "still-pending-progressing"
          : "still-pending-stalled";
      }
      return "unknown";
    };
    const readyRecoveryPostClearanceFollowThrough = (inspection) =>
      expectReadyRuntime &&
      inspection.recoveryLaneVisible &&
      inspection.recoveryOutcomeActive &&
      inspection.recoveryOutcomeLabel === "已完成当前收尾" &&
      inspection.recoveryFollowThroughActive &&
      inspection.recoveryFollowThroughLabel.includes("重新 fresh 启动");
    const readyRecoveryPostClearanceContinuationBoundary = (inspection) =>
      expectReadyRuntime &&
      inspection.recoveryLaneVisible &&
      inspection.recoveryOutcomeActive &&
      inspection.recoveryOutcomeLabel === "已进入下一段" &&
      inspection.primaryActionKey === "continue" &&
      inspection.primaryActionLabel.includes("继续下一段 bounded batch") &&
      inspection.sessionLoopCanContinue;
    const readyRecoveryPostClearanceContinuationPending = (inspection) =>
      expectReadyRuntime &&
      inspection.pendingActionKey === "continue" &&
      inspection.primaryActionLabel.includes("继续下一段 bounded batch");
    const readyRecoveryPostClearanceContinuationSettled = (
      inspection,
      boundaryInspection,
    ) =>
      expectReadyRuntime &&
      inspection.pendingActionKey === "" &&
      (inspection.sessionId !== (boundaryInspection.sessionId || "") ||
        inspection.notice !== (boundaryInspection.notice || "") ||
        inspection.recoveryLaneVisible !== boundaryInspection.recoveryLaneVisible ||
        inspection.recoveryOutcomeActive !==
          boundaryInspection.recoveryOutcomeActive ||
        inspection.recoveryOutcomeLabel !==
          (boundaryInspection.recoveryOutcomeLabel || "") ||
        inspection.primaryActionKey !==
          (boundaryInspection.primaryActionKey || "") ||
        inspection.primaryActionLabel !==
          (boundaryInspection.primaryActionLabel || "") ||
        inspection.currentEndingLabel !==
          (boundaryInspection.currentEndingLabel || "") ||
        inspection.currentSessionLoopLabel !==
          (boundaryInspection.currentSessionLoopLabel || ""));
    const readyRecoveryPostClearanceContinuationPendingProgressing = (
      inspection,
      pendingInspection,
    ) =>
      expectReadyRuntime &&
      readyRecoveryPostClearanceContinuationPending(inspection) &&
      (inspection.sessionId !== (pendingInspection.sessionId || "") ||
        inspection.notice !== (pendingInspection.notice || "") ||
        inspection.currentEndingLabel !==
          (pendingInspection.currentEndingLabel || "") ||
        inspection.currentSessionLoopLabel !==
          (pendingInspection.currentSessionLoopLabel || ""));
    const classifyReadyRecoveryPostClearanceContinuationPending = (
      inspection,
      boundaryInspection,
      sawPendingProgress,
    ) => {
      if (
        readyRecoveryPostClearanceContinuationSettled(
          inspection,
          boundaryInspection,
        )
      ) {
        return "settled-or-boundary";
      }
      if (readyRecoveryPostClearanceContinuationPending(inspection)) {
        return sawPendingProgress ? "pending-progressing" : "pending-stalled";
      }
      return "unknown";
    };
    let laneStep = {
      matched: true,
      inspection: initialInspection,
    };
    details.initial_blocker_label = laneStep.inspection.recoveryBlockerLabel || "";
    details.initial_blocker_text = laneStep.inspection.recoveryBlockerText || "";
    if (!details.initial_session_id) {
      details.initial_session_id = laneStep.inspection.sessionId || "";
    }
    if (expectProtectiveAbort) {
      stages.protective_abort_detected = true;
    }
    stages.recovery_action_ready = true;
    details.recovery_action_label = laneStep.inspection.recoveryActionLabel || "";
    publishProgress(laneStep.inspection);

    const recoveryClicked = await executeRecoverySmokeAction(
      windowRef,
      "clickRecoveryAction",
    );
    if (!recoveryClicked) {
      throw new Error("Electron click-through smoke 未能触发 recovery CTA。");
    }
    stages.recovery_action_clicked = true;
    publishProgress(laneStep.inspection);

    laneStep = await waitForRecoverySmokeState(
      windowRef,
      (inspection) => inspection.recoveryHandoffActive,
      remainingMs(),
    );
    if (!laneStep.matched) {
      throw new Error("Electron click-through smoke 未观察到 recovery handoff。");
    }
    stages.recovery_handoff_seen = true;
    details.first_handoff_label = laneStep.inspection.recoveryHandoffLabel || "";
    publishProgress(laneStep.inspection);

    laneStep = await waitForRecoverySmokeState(
      windowRef,
      (inspection) =>
        inspection.recoveryOutcomeActive &&
        inspection.recoveryFollowThroughActive &&
        (!expectContinuationBranch ||
          (inspection.recoveryOutcomeLabel === "已进入下一段" &&
            inspection.recoveryFollowThroughLabel === "继续下一段 bounded batch")),
      remainingMs(),
    );
    if (!laneStep.matched) {
      throw new Error(
        expectContinuationBranch
          ? "Electron click-through smoke 未观察到 continuation branch outcome 与 continue follow-through CTA。"
          : "Electron click-through smoke 未观察到 recovery outcome 与 follow-through CTA。",
      );
    }
    stages.recovery_outcome_seen = true;
    details.first_outcome_label = laneStep.inspection.recoveryOutcomeLabel || "";
    details.follow_through_label =
      laneStep.inspection.recoveryFollowThroughLabel || "";
    details.follow_through_breadcrumb_text =
      laneStep.inspection.recoveryFollowThroughBreadcrumbText || "";
    if (expectContinuationBranch) {
      stages.continuation_follow_through_ready = true;
    }
    publishProgress(laneStep.inspection);
    const followThroughSessionId = laneStep.inspection.sessionId || "";

    const followThroughClicked = await executeRecoverySmokeAction(
      windowRef,
      "clickFollowThroughAction",
    );
    if (!followThroughClicked) {
      throw new Error("Electron click-through smoke 未能触发 follow-through CTA。");
    }
    stages.follow_through_clicked = true;
    publishProgress(laneStep.inspection);
    await new Promise((resolve) => setTimeout(resolve, 250));
    const immediatePostFollowThroughInspection = await inspectLoadedPage(windowRef);
    publishProgress(immediatePostFollowThroughInspection);
    if (recoveryFollowThroughCarryOverPredicate(immediatePostFollowThroughInspection)) {
      laneStep = {
        matched: true,
        inspection: immediatePostFollowThroughInspection,
      };
    } else {
      laneStep = await waitForRecoverySmokeState(
        windowRef,
        (inspection) => recoveryFollowThroughCarryOverPredicate(inspection),
        remainingMs(),
      );
    }

    if (!laneStep.matched) {
      throw new Error(
        "Electron click-through smoke 未观察到 follow-through handoff provenance carry-over。",
      );
    }
    stages.follow_through_carry_over_seen = true;
    details.carry_over_text =
      laneStep.inspection.recoveryHandoffProvenanceText ||
      laneStep.inspection.recoveryFollowThroughBreadcrumbText ||
      laneStep.inspection.recoveryOutcomeLabel ||
      "";
    if (
      expectReadyRuntime &&
      laneStep.inspection.sessionId !== followThroughSessionId
    ) {
      details.post_follow_through_session_id = laneStep.inspection.sessionId || "";
    }
    publishProgress(laneStep.inspection);

    if (
      expectReadyRuntime &&
      Boolean(followThroughSessionId) &&
      laneStep.inspection &&
      laneStep.inspection.sessionId !== followThroughSessionId &&
      laneStep.inspection.recoveryOutcomeActive &&
      !laneStep.inspection.recoveryHandoffActive
    ) {
      stages.post_follow_through_outcome_seen = true;
      details.post_follow_through_outcome_label =
        laneStep.inspection.recoveryOutcomeLabel || "";
      return {
        success: true,
        stages,
        details,
        finalInspection: laneStep.inspection || null,
      };
    }
    if (readyRecoveryFollowThroughConverged(laneStep.inspection)) {
      stages.post_follow_through_outcome_seen = true;
      details.post_follow_through_outcome_label =
        laneStep.inspection.recoveryOutcomeLabel || "";
      return {
        success: true,
        stages,
        details,
        finalInspection: laneStep.inspection || null,
      };
    }
    if (readyRecoveryFollowThroughPending(laneStep.inspection)) {
      stages.post_follow_through_outcome_seen = true;
      details.post_follow_through_outcome_label =
        laneStep.inspection.primaryActionLabel ||
        laneStep.inspection.notice ||
        "";
      publishProgress(laneStep.inspection);
      const pendingInspection = laneStep.inspection;
      const pendingProbeDeadline =
        Date.now() + Math.min(12000, remainingMs());
      let probeInspection = pendingInspection;
      let sawPendingProgress = false;
      while (Date.now() < pendingProbeDeadline) {
        await new Promise((resolve) => setTimeout(resolve, 500));
        probeInspection = await inspectLoadedPage(windowRef);
        if (
          readyRecoveryFollowThroughPendingProgressing(
            probeInspection,
            pendingInspection,
          )
        ) {
          sawPendingProgress = true;
        }
        publishProgress(probeInspection);
        if (
          readyRecoveryFollowThroughSettled(
            probeInspection,
            pendingInspection,
          ) ||
          readyRecoveryFollowThroughBoundary(
            probeInspection,
            pendingInspection,
          )
        ) {
          stages.post_follow_through_settled_seen = true;
          details.post_follow_through_settled_label =
            probeInspection.recoveryOutcomeLabel ||
            (probeInspection.primaryActionKey === "continue"
              ? probeInspection.primaryActionLabel
              : "") ||
            probeInspection.currentEndingLabel ||
            probeInspection.currentSessionLoopLabel ||
            probeInspection.primaryActionLabel ||
            "";
          details.post_follow_through_settled_notice =
            probeInspection.notice || "";
          details.post_follow_through_settled_result_kind =
            classifyReadyContinuationResult(probeInspection);
          laneStep = {
            matched: true,
            inspection: probeInspection,
          };
          publishProgress(laneStep.inspection);
          return {
            success: true,
            stages,
            details,
            finalInspection: laneStep.inspection || null,
          };
        }
      }
      const pendingProbeKind = classifyReadyRecoveryFollowThroughPendingProbe(
        probeInspection,
        pendingInspection,
        sawPendingProgress,
      );
      if (pendingProbeKind === "pending-progressing") {
        stages.post_follow_through_pending_progress_seen = true;
      } else if (pendingProbeKind === "pending-stalled") {
        stages.post_follow_through_pending_stalled_seen = true;
      } else {
        throw new Error(
          "Electron click-through smoke 未能判定 recovery follow-through pending 的 persistence 状态。",
        );
      }
      details.post_follow_through_pending_probe_label =
        ((probeInspection.pendingActionKey === "continue" ||
          probeInspection.primaryActionKey === "continue")
          ? probeInspection.primaryActionLabel
          : "") ||
        probeInspection.currentEndingLabel ||
        probeInspection.currentSessionLoopLabel ||
        probeInspection.primaryActionLabel ||
        "";
      details.post_follow_through_pending_probe_notice =
        probeInspection.notice || "";
      details.post_follow_through_pending_probe_result_kind =
        classifyReadyRecoveryPendingResult(probeInspection);
      details.post_follow_through_pending_probe_persistence_kind =
        pendingProbeKind;
      const clearanceBaseline = probeInspection;
      const clearanceProbeDeadline =
        Date.now() + Math.min(12000, remainingMs());
      let clearanceInspection = clearanceBaseline;
      let sawClearancePendingProgress = false;
      while (Date.now() < clearanceProbeDeadline) {
        await new Promise((resolve) => setTimeout(resolve, 500));
        clearanceInspection = await inspectLoadedPage(windowRef);
        if (
          readyRecoveryFollowThroughPendingProgressing(
            clearanceInspection,
            clearanceBaseline,
          )
        ) {
          sawClearancePendingProgress = true;
        }
        publishProgress(clearanceInspection);
        if (
          readyRecoveryFollowThroughPendingClearance(
            clearanceInspection,
            clearanceBaseline,
          )
        ) {
          stages.post_follow_through_pending_clearance_seen = true;
          details.post_follow_through_pending_clearance_label =
            clearanceInspection.recoveryOutcomeLabel ||
            ((clearanceInspection.pendingActionKey === "continue" ||
              clearanceInspection.primaryActionKey === "continue")
              ? clearanceInspection.primaryActionLabel
              : "") ||
            clearanceInspection.currentEndingLabel ||
            clearanceInspection.currentSessionLoopLabel ||
            clearanceInspection.primaryActionLabel ||
            "";
          details.post_follow_through_pending_clearance_notice =
            clearanceInspection.notice || "";
          details.post_follow_through_pending_clearance_result_kind =
            classifyReadyRecoveryPendingResult(clearanceInspection);
          details.post_follow_through_pending_clearance_transition_kind =
            `cleared:${classifyReadyContinuationResult(clearanceInspection)}`;
          if (readyRecoveryPostClearanceFollowThrough(clearanceInspection)) {
            stages.post_clearance_follow_through_ready = true;
            details.post_clearance_follow_through_label =
              clearanceInspection.recoveryFollowThroughLabel || "";
            publishProgress(clearanceInspection);
            const postClearanceSessionId = clearanceInspection.sessionId || "";
            const postClearanceNotice = clearanceInspection.notice || "";
            const postClearanceClicked = await executeRecoverySmokeAction(
              windowRef,
              "clickFollowThroughAction",
            );
            if (!postClearanceClicked) {
              throw new Error(
                "Electron click-through smoke 未能触发 cleared recovery boundary 的 same-source follow-through。",
              );
            }
            stages.post_clearance_follow_through_clicked = true;
            publishProgress(clearanceInspection);
            const postClearancePendingStep = await waitForRecoverySmokeState(
              windowRef,
              (inspection) =>
                inspection.pendingActionKey === "bootstrap" ||
                inspection.primaryActionLabel === "正在 fresh 重开当前 demo",
              remainingMs(),
            );
            if (!postClearancePendingStep.matched) {
              throw new Error(
                "Electron click-through smoke 未观察到 cleared recovery boundary 的 same-source fresh restart handoff。",
              );
            }
            stages.post_clearance_follow_through_pending_seen = true;
            details.post_clearance_follow_through_pending_label =
              postClearancePendingStep.inspection.primaryActionLabel || "";
            publishProgress(postClearancePendingStep.inspection);
            const postClearanceResultStep = await waitForRecoverySmokeState(
              windowRef,
              (inspection) =>
                inspection.pendingActionKey === "" &&
                ((Boolean(postClearanceSessionId) &&
                  inspection.sessionId !== postClearanceSessionId) ||
                  inspection.notice !== postClearanceNotice ||
                  inspection.recoveryLaneVisible ||
                  inspection.recoveryOutcomeActive ||
                  readyPrimaryActionPredicate(inspection)),
              remainingMs(),
            );
            if (!postClearanceResultStep.matched) {
              throw new Error(
                "Electron click-through smoke 未观察到 cleared recovery boundary follow-through 的下一稳定态。",
              );
            }
            stages.post_clearance_follow_through_result_seen = true;
            details.post_clearance_follow_through_notice =
              postClearanceResultStep.inspection.notice || "";
            details.post_clearance_follow_through_session_id =
              postClearanceResultStep.inspection.sessionId || "";
            details.post_clearance_follow_through_result_kind =
              classifyReadyContinuationResult(postClearanceResultStep.inspection);
            if (
              readyRecoveryPostClearanceContinuationBoundary(
                postClearanceResultStep.inspection,
              )
            ) {
              stages.post_clearance_continuation_ready = true;
              details.post_clearance_continuation_label =
                postClearanceResultStep.inspection.primaryActionLabel || "";
              publishProgress(postClearanceResultStep.inspection);
              const postClearanceContinuationBoundaryInspection =
                postClearanceResultStep.inspection;
              const postClearanceContinuationClicked =
                await executeRecoverySmokeAction(
                  windowRef,
                  "clickPrimaryAction",
                );
              if (!postClearanceContinuationClicked) {
                throw new Error(
                  "Electron click-through smoke 未能触发 cleared recovery continuation branch 的 same-source continue。",
                );
              }
              stages.post_clearance_continuation_clicked = true;
              publishProgress(postClearanceContinuationBoundaryInspection);

              const postClearanceContinuationPendingStep =
                await waitForRecoverySmokeState(
                  windowRef,
                  (inspection) =>
                    readyRecoveryPostClearanceContinuationPending(inspection),
                  remainingMs(),
                );
              if (!postClearanceContinuationPendingStep.matched) {
                throw new Error(
                  "Electron click-through smoke 未观察到 cleared recovery continuation branch 的 continue handoff。",
                );
              }
              stages.post_clearance_continuation_pending_seen = true;
              details.post_clearance_continuation_pending_label =
                postClearanceContinuationPendingStep.inspection.primaryActionLabel ||
                "";
              publishProgress(postClearanceContinuationPendingStep.inspection);

              const postClearanceContinuationDeadline =
                Date.now() + Math.min(12000, remainingMs());
              let postClearanceContinuationInspection =
                postClearanceContinuationPendingStep.inspection;
              let sawPostClearanceContinuationProgress = false;
              while (Date.now() < postClearanceContinuationDeadline) {
                await new Promise((resolve) => setTimeout(resolve, 500));
                postClearanceContinuationInspection = await inspectLoadedPage(
                  windowRef,
                );
                if (
                  readyRecoveryPostClearanceContinuationPendingProgressing(
                    postClearanceContinuationInspection,
                    postClearanceContinuationPendingStep.inspection,
                  )
                ) {
                  sawPostClearanceContinuationProgress = true;
                }
                publishProgress(postClearanceContinuationInspection);
                if (
                  readyRecoveryPostClearanceContinuationSettled(
                    postClearanceContinuationInspection,
                    postClearanceContinuationBoundaryInspection,
                  )
                ) {
                  stages.post_clearance_continuation_result_seen = true;
                  details.post_clearance_continuation_notice =
                    postClearanceContinuationInspection.notice || "";
                  details.post_clearance_continuation_session_id =
                    postClearanceContinuationInspection.sessionId || "";
                  details.post_clearance_continuation_result_kind =
                    classifyReadyRecoveryPendingResult(
                      postClearanceContinuationInspection,
                    );
                  details.post_clearance_continuation_persistence_kind =
                    "settled-or-boundary";
                  laneStep = {
                    matched: true,
                    inspection: postClearanceContinuationInspection,
                  };
                  publishProgress(laneStep.inspection);
                  return {
                    success: true,
                    stages,
                    details,
                    finalInspection: laneStep.inspection || null,
                  };
                }
              }

              const postClearanceContinuationKind =
                classifyReadyRecoveryPostClearanceContinuationPending(
                  postClearanceContinuationInspection,
                  postClearanceContinuationBoundaryInspection,
                  sawPostClearanceContinuationProgress,
                );
              if (postClearanceContinuationKind === "unknown") {
                throw new Error(
                  "Electron click-through smoke 未能判定 cleared recovery continuation branch 的结果。",
                );
              }
              stages.post_clearance_continuation_result_seen = true;
              details.post_clearance_continuation_notice =
                postClearanceContinuationInspection.notice || "";
              details.post_clearance_continuation_session_id =
                postClearanceContinuationInspection.sessionId || "";
              details.post_clearance_continuation_result_kind =
                classifyReadyRecoveryPendingResult(
                  postClearanceContinuationInspection,
                );
              details.post_clearance_continuation_persistence_kind =
                postClearanceContinuationKind;
              laneStep = {
                matched: true,
                inspection: postClearanceContinuationInspection,
              };
              publishProgress(laneStep.inspection);
              return {
                success: true,
                stages,
                details,
                finalInspection: laneStep.inspection || null,
              };
            }
            laneStep = {
              matched: true,
              inspection: postClearanceResultStep.inspection,
            };
            publishProgress(laneStep.inspection);
            return {
              success: true,
              stages,
              details,
              finalInspection: laneStep.inspection || null,
            };
          }
          laneStep = {
            matched: true,
            inspection: clearanceInspection,
          };
          publishProgress(laneStep.inspection);
          return {
            success: true,
            stages,
            details,
            finalInspection: laneStep.inspection || null,
          };
        }
      }
      const clearanceTransitionKind =
        classifyReadyRecoveryFollowThroughPendingClearance(
          clearanceInspection,
          clearanceBaseline,
          sawClearancePendingProgress,
        );
      if (clearanceTransitionKind === "still-pending-progressing") {
        stages.post_follow_through_pending_clearance_progress_seen = true;
      } else if (clearanceTransitionKind === "still-pending-stalled") {
        stages.post_follow_through_pending_clearance_stalled_seen = true;
      } else {
        throw new Error(
          "Electron click-through smoke 未能判定 recovery follow-through pending-clearance transition。",
        );
      }
      details.post_follow_through_pending_clearance_label =
        ((clearanceInspection.pendingActionKey === "continue" ||
          clearanceInspection.primaryActionKey === "continue")
          ? clearanceInspection.primaryActionLabel
          : "") ||
        clearanceInspection.currentEndingLabel ||
        clearanceInspection.currentSessionLoopLabel ||
        clearanceInspection.primaryActionLabel ||
        "";
      details.post_follow_through_pending_clearance_notice =
        clearanceInspection.notice || "";
      details.post_follow_through_pending_clearance_result_kind =
        classifyReadyRecoveryPendingResult(clearanceInspection);
      details.post_follow_through_pending_clearance_transition_kind =
        clearanceTransitionKind;
      laneStep = {
        matched: true,
        inspection: clearanceInspection,
      };
      publishProgress(laneStep.inspection);
      return {
        success: true,
        stages,
        details,
        finalInspection: laneStep.inspection || null,
      };
    }

    const postOutcomeStep = await waitForRecoverySmokeState(
      windowRef,
      (inspection) =>
        inspection.recoveryOutcomeActive &&
        !inspection.recoveryHandoffActive &&
        (!expectContinuationBranch ||
          inspection.recoveryOutcomeLabel === "已完成当前收尾"),
      Math.min(10000, remainingMs()),
    );
    if (!postOutcomeStep.matched && expectContinuationBranch) {
      throw new Error(
        "Electron click-through smoke 未观察到 continuation follow-through 的收尾 outcome。",
      );
    }
    if (postOutcomeStep.matched) {
      stages.post_follow_through_outcome_seen = true;
      details.post_follow_through_outcome_label =
        postOutcomeStep.inspection.recoveryOutcomeLabel || "";
      laneStep = postOutcomeStep;
      publishProgress(laneStep.inspection);
    }

    return {
      success: true,
      stages,
      details,
      finalInspection: laneStep.inspection || null,
    };
  };

  let step = null;
  while (true) {
    step = await waitForRecoverySmokeState(
      windowRef,
      (inspection) =>
        recoveryReadyPredicate(inspection) ||
        readyContinuationPrimaryActionPredicate(inspection) ||
        readyPrimaryActionPredicate(inspection),
      remainingMs(),
    );
    if (!step.matched) {
      throw new Error(
        expectReadyRuntime
          ? "Electron click-through smoke 未等到 real-Ollama ready recovery CTA，且多次 ready rerun 后仍未进入可恢复分支。"
          : expectProtectiveAbort
            ? "Electron click-through smoke 未等到第一屏 protective-abort recovery CTA 就绪。"
          : "Electron click-through smoke 未等到第一屏 recovery CTA 就绪。",
      );
    }
    if (recoveryReadyPredicate(step.inspection)) {
      return await runRecoveryLaneClickThroughFlow(step.inspection);
    }
    if (readyContinuationPrimaryActionPredicate(step.inspection)) {
      details.initial_session_id = step.inspection.sessionId || "";
      details.initial_notice = step.inspection.notice || "";
      details.recovery_action_label = step.inspection.primaryActionLabel || "";
      stages.real_ready_continuation_chain_ready = true;
      publishProgress(step.inspection);
      let continuationInspection = step.inspection;
      let previousNotice = step.inspection.notice || "";
      let previousSessionId = step.inspection.sessionId || "";
      let hopIndex = 0;
      while (hopIndex < maxReadyContinuationHops) {
        const primaryClicked = await executeRecoverySmokeAction(
          windowRef,
          "clickPrimaryAction",
        );
        if (!primaryClicked) {
          throw new Error(
            "Electron click-through smoke 未能触发 real-ready continuation 下一步动作。",
          );
        }
        hopIndex += 1;
        details.ready_continuation_hops_completed = hopIndex;
        if (hopIndex === 1) {
          stages.real_ready_continuation_clicked = true;
        }
        publishProgress(continuationInspection);

        const continuationPendingStep = await waitForRecoverySmokeState(
          windowRef,
          (inspection) =>
            inspection.pendingActionKey === "continue" ||
            inspection.primaryActionLabel === "正在继续下一段 bounded batch",
          remainingMs(),
        );
        if (!continuationPendingStep.matched) {
          throw new Error(
            "Electron click-through smoke 未观察到 real-ready continuation handoff。",
          );
        }
        if (hopIndex === 1) {
          stages.real_ready_continuation_pending_seen = true;
          details.continuation_pending_label =
            continuationPendingStep.inspection.primaryActionLabel || "";
        } else {
          details.second_hop_pending_label =
            continuationPendingStep.inspection.primaryActionLabel || "";
        }
        publishProgress(continuationPendingStep.inspection);

        const continuationResultStep = await waitForRecoverySmokeState(
          windowRef,
          (inspection) =>
            inspection.pendingActionKey === "" &&
            (inspection.notice !== previousNotice ||
              inspection.recoveryLaneVisible ||
              inspection.recoveryOutcomeActive ||
              inspection.sessionId !== previousSessionId),
          remainingMs(),
        );
        if (!continuationResultStep.matched) {
          throw new Error(
            "Electron click-through smoke 未观察到 real-ready continuation 下一状态。",
          );
        }
        continuationInspection = continuationResultStep.inspection;
        details.final_result_kind =
          classifyReadyContinuationResult(continuationInspection);
        details.final_ending_label =
          continuationInspection.currentEndingLabel || "";
        details.final_session_loop_label =
          continuationInspection.currentSessionLoopLabel || "";
        if (hopIndex === 1) {
          stages.real_ready_continuation_result_seen = true;
          details.post_continue_notice = continuationInspection.notice || "";
          details.post_continue_primary_action_label =
            continuationInspection.primaryActionLabel || "";
        } else {
          stages.real_ready_multi_hop_completed = true;
          details.second_hop_notice = continuationInspection.notice || "";
        }
        publishProgress(continuationInspection);

        if (details.final_result_kind !== "continuation-ready") {
          stages.real_ready_explicit_result_seen = true;
          if (details.final_result_kind === "recovery-lane") {
            return await runRecoveryLaneClickThroughFlow(continuationInspection);
          }
          if (details.final_result_kind.startsWith("ending:")) {
            if (!readyTerminalFollowThroughPredicate(continuationInspection)) {
              throw new Error(
                "Electron click-through smoke 在 real-ready terminal outcome 后未发现可复用的 same-source fresh restart next action。",
              );
            }
            stages.real_ready_terminal_follow_through_ready = true;
            details.terminal_follow_through_label =
              continuationInspection.primaryActionLabel || "";
            publishProgress(continuationInspection);
            const terminalSessionId = continuationInspection.sessionId || "";
            const terminalNotice = continuationInspection.notice || "";
            const terminalClicked = await executeRecoverySmokeAction(
              windowRef,
              "clickPrimaryAction",
            );
            if (!terminalClicked) {
              throw new Error(
                "Electron click-through smoke 未能触发 real-ready terminal same-source fresh restart。",
              );
            }
            stages.real_ready_terminal_follow_through_clicked = true;
            publishProgress(continuationInspection);

            const terminalPendingStep = await waitForRecoverySmokeState(
              windowRef,
              (inspection) =>
                inspection.pendingActionKey === "bootstrap" ||
                inspection.primaryActionLabel === "正在 fresh 重开当前 demo",
              remainingMs(),
            );
            if (!terminalPendingStep.matched) {
              throw new Error(
                "Electron click-through smoke 未观察到 real-ready terminal follow-through handoff。",
              );
            }
            stages.real_ready_terminal_follow_through_pending_seen = true;
            details.terminal_follow_through_pending_label =
              terminalPendingStep.inspection.primaryActionLabel || "";
            publishProgress(terminalPendingStep.inspection);

            const terminalResultStep = await waitForRecoverySmokeState(
              windowRef,
              (inspection) =>
                inspection.pendingActionKey === "" &&
                ((Boolean(terminalSessionId) &&
                  inspection.sessionId !== terminalSessionId) ||
                  inspection.notice !== terminalNotice ||
                  inspection.recoveryLaneVisible ||
                  inspection.recoveryOutcomeActive ||
                  readyPrimaryActionPredicate(inspection)),
              remainingMs(),
            );
            if (!terminalResultStep.matched) {
              throw new Error(
                "Electron click-through smoke 未观察到 real-ready terminal follow-through 已进入新的第一屏或下一状态。",
              );
            }
            stages.real_ready_terminal_follow_through_result_seen = true;
            details.terminal_follow_through_notice =
              terminalResultStep.inspection.notice || "";
            details.terminal_follow_through_session_id =
              terminalResultStep.inspection.sessionId || "";
            details.terminal_follow_through_result_kind =
              classifyReadyContinuationResult(terminalResultStep.inspection);
            publishProgress(terminalResultStep.inspection);
            if (
              details.terminal_follow_through_result_kind === "recovery-lane"
            ) {
              return await runRecoveryLaneClickThroughFlow(
                terminalResultStep.inspection,
              );
            }
            if (
              details.terminal_follow_through_result_kind === "continuation-ready"
            ) {
              stages.real_ready_restarted_run_reentry_ready = true;
              details.restarted_run_reentry_session_id =
                terminalResultStep.inspection.sessionId || "";
              details.restarted_run_reentry_label =
                terminalResultStep.inspection.primaryActionLabel || "";
              publishProgress(terminalResultStep.inspection);
              const restartedSessionId = terminalResultStep.inspection.sessionId || "";
              const restartedNotice = terminalResultStep.inspection.notice || "";
              const restartedClicked = await executeRecoverySmokeAction(
                windowRef,
                "clickPrimaryAction",
              );
              if (!restartedClicked) {
                throw new Error(
                  "Electron click-through smoke 未能触发 real-ready restarted-run continuation re-entry。",
                );
              }
              stages.real_ready_restarted_run_reentry_clicked = true;
              publishProgress(terminalResultStep.inspection);

              const restartedPendingStep = await waitForRecoverySmokeState(
                windowRef,
                (inspection) =>
                  inspection.pendingActionKey === "continue" ||
                  inspection.primaryActionLabel === "正在继续下一段 bounded batch",
                remainingMs(),
              );
              if (!restartedPendingStep.matched) {
                throw new Error(
                  "Electron click-through smoke 未观察到 real-ready restarted-run continuation handoff。",
                );
              }
              stages.real_ready_restarted_run_reentry_pending_seen = true;
              details.restarted_run_reentry_pending_label =
                restartedPendingStep.inspection.primaryActionLabel || "";
              publishProgress(restartedPendingStep.inspection);

              const restartedResultStep = await waitForRecoverySmokeState(
                windowRef,
                (inspection) =>
                  inspection.pendingActionKey === "" &&
                  (inspection.notice !== restartedNotice ||
                    inspection.recoveryLaneVisible ||
                    inspection.recoveryOutcomeActive ||
                    inspection.currentEndingLabel !==
                      terminalResultStep.inspection.currentEndingLabel ||
                    inspection.currentSessionLoopLabel !==
                      terminalResultStep.inspection.currentSessionLoopLabel ||
                    inspection.sessionId !== restartedSessionId),
                remainingMs(),
              );
              if (!restartedResultStep.matched) {
                throw new Error(
                  "Electron click-through smoke 未观察到 real-ready restarted-run 第一跳结果。",
                );
              }
              stages.real_ready_restarted_run_reentry_result_seen = true;
              details.restarted_run_reentry_notice =
                restartedResultStep.inspection.notice || "";
              details.restarted_run_reentry_result_kind =
                classifyReadyContinuationResult(restartedResultStep.inspection);
              publishProgress(restartedResultStep.inspection);
              if (
                details.restarted_run_reentry_result_kind === "recovery-lane"
              ) {
                return await runRecoveryLaneClickThroughFlow(
                  restartedResultStep.inspection,
                );
              }
              if (
                details.restarted_run_reentry_result_kind.startsWith("ending:")
              ) {
                if (!readyTerminalFollowThroughPredicate(restartedResultStep.inspection)) {
                  throw new Error(
                    "Electron click-through smoke 在 real-ready second-cycle terminal outcome 后未发现可复用的 same-source fresh restart next action。",
                  );
                }
                stages.real_ready_second_cycle_boundary_ready = true;
                details.second_cycle_boundary_label =
                  restartedResultStep.inspection.primaryActionLabel || "";
                publishProgress(restartedResultStep.inspection);
                const secondCycleSessionId =
                  restartedResultStep.inspection.sessionId || "";
                const secondCycleNotice = restartedResultStep.inspection.notice || "";
                const secondCycleClicked = await executeRecoverySmokeAction(
                  windowRef,
                  "clickPrimaryAction",
                );
                if (!secondCycleClicked) {
                  throw new Error(
                    "Electron click-through smoke 未能触发 real-ready second-cycle terminal same-source fresh restart。",
                  );
                }
                stages.real_ready_second_cycle_boundary_clicked = true;
                publishProgress(restartedResultStep.inspection);

                const secondCyclePendingStep = await waitForRecoverySmokeState(
                  windowRef,
                  (inspection) =>
                    inspection.pendingActionKey === "bootstrap" ||
                    inspection.primaryActionLabel === "正在 fresh 重开当前 demo",
                  remainingMs(),
                );
                if (!secondCyclePendingStep.matched) {
                  throw new Error(
                    "Electron click-through smoke 未观察到 real-ready second-cycle terminal follow-through handoff。",
                  );
                }
                stages.real_ready_second_cycle_boundary_pending_seen = true;
                details.second_cycle_boundary_pending_label =
                  secondCyclePendingStep.inspection.primaryActionLabel || "";
                publishProgress(secondCyclePendingStep.inspection);

                const secondCycleResultStep = await waitForRecoverySmokeState(
                  windowRef,
                  (inspection) =>
                    inspection.pendingActionKey === "" &&
                    ((Boolean(secondCycleSessionId) &&
                      inspection.sessionId !== secondCycleSessionId) ||
                      inspection.notice !== secondCycleNotice ||
                      inspection.recoveryLaneVisible ||
                      inspection.recoveryOutcomeActive ||
                      readyPrimaryActionPredicate(inspection)),
                  remainingMs(),
                );
                if (!secondCycleResultStep.matched) {
                  throw new Error(
                    "Electron click-through smoke 未观察到 real-ready second-cycle terminal 边界 next-state。",
                  );
                }
                stages.real_ready_second_cycle_boundary_result_seen = true;
                details.second_cycle_boundary_notice =
                  secondCycleResultStep.inspection.notice || "";
                details.second_cycle_boundary_session_id =
                  secondCycleResultStep.inspection.sessionId || "";
                details.second_cycle_boundary_result_kind =
                  classifyReadyContinuationResult(secondCycleResultStep.inspection);
                publishProgress(secondCycleResultStep.inspection);
                if (
                  details.second_cycle_boundary_result_kind === "recovery-lane"
                ) {
                  return await runRecoveryLaneClickThroughFlow(
                    secondCycleResultStep.inspection,
                  );
                }
                if (
                  details.second_cycle_boundary_result_kind === "continuation-ready"
                ) {
                  stages.real_ready_third_session_reentry_ready = true;
                  details.third_session_reentry_session_id =
                    secondCycleResultStep.inspection.sessionId || "";
                  details.third_session_reentry_label =
                    secondCycleResultStep.inspection.primaryActionLabel || "";
                  publishProgress(secondCycleResultStep.inspection);
                  const thirdSessionId = secondCycleResultStep.inspection.sessionId || "";
                  const thirdSessionNotice = secondCycleResultStep.inspection.notice || "";
                  const thirdSessionClicked = await executeRecoverySmokeAction(
                    windowRef,
                    "clickPrimaryAction",
                  );
                  if (!thirdSessionClicked) {
                    throw new Error(
                      "Electron click-through smoke 未能触发 real-ready third-session continuation re-entry。",
                    );
                  }
                  stages.real_ready_third_session_reentry_clicked = true;
                  publishProgress(secondCycleResultStep.inspection);

                  const thirdSessionPendingStep = await waitForRecoverySmokeState(
                    windowRef,
                    (inspection) =>
                      inspection.pendingActionKey === "continue" ||
                      inspection.primaryActionLabel === "正在继续下一段 bounded batch",
                    remainingMs(),
                  );
                  if (!thirdSessionPendingStep.matched) {
                    throw new Error(
                      "Electron click-through smoke 未观察到 real-ready third-session continuation handoff。",
                    );
                  }
                  stages.real_ready_third_session_reentry_pending_seen = true;
                  details.third_session_reentry_pending_label =
                    thirdSessionPendingStep.inspection.primaryActionLabel || "";
                  publishProgress(thirdSessionPendingStep.inspection);

                  const thirdSessionResultStep = await waitForRecoverySmokeState(
                    windowRef,
                    (inspection) =>
                      inspection.pendingActionKey === "" &&
                      (inspection.notice !== thirdSessionNotice ||
                        inspection.recoveryLaneVisible ||
                        inspection.recoveryOutcomeActive ||
                        inspection.currentEndingLabel !==
                          secondCycleResultStep.inspection.currentEndingLabel ||
                        inspection.currentSessionLoopLabel !==
                          secondCycleResultStep.inspection.currentSessionLoopLabel ||
                        inspection.sessionId !== thirdSessionId),
                    remainingMs(),
                  );
                  if (!thirdSessionResultStep.matched) {
                    throw new Error(
                      "Electron click-through smoke 未观察到 real-ready third-session 第一跳结果。",
                    );
                  }
                  stages.real_ready_third_session_reentry_result_seen = true;
                  details.third_session_reentry_notice =
                    thirdSessionResultStep.inspection.notice || "";
                  details.third_session_reentry_result_kind =
                    classifyReadyContinuationResult(thirdSessionResultStep.inspection);
                  publishProgress(thirdSessionResultStep.inspection);
                  if (
                    details.third_session_reentry_result_kind === "recovery-lane"
                  ) {
                    return await runRecoveryLaneClickThroughFlow(
                      thirdSessionResultStep.inspection,
                    );
                  }
                  if (
                    details.third_session_reentry_result_kind === "continuation-ready"
                  ) {
                    stages.real_ready_third_session_multi_hop_ready = true;
                    details.third_session_multi_hop_label =
                      thirdSessionResultStep.inspection.primaryActionLabel || "";
                    publishProgress(thirdSessionResultStep.inspection);
                    const thirdSessionMultiHopId =
                      thirdSessionResultStep.inspection.sessionId || "";
                    const thirdSessionMultiHopNotice =
                      thirdSessionResultStep.inspection.notice || "";
                    const thirdSessionMultiHopClicked =
                      await executeRecoverySmokeAction(
                        windowRef,
                        "clickPrimaryAction",
                      );
                    if (!thirdSessionMultiHopClicked) {
                      throw new Error(
                        "Electron click-through smoke 未能触发 real-ready third-session 第二跳 continuation。",
                      );
                    }
                    stages.real_ready_third_session_multi_hop_clicked = true;
                    publishProgress(thirdSessionResultStep.inspection);

                    const thirdSessionMultiHopPendingStep =
                      await waitForRecoverySmokeState(
                        windowRef,
                        (inspection) =>
                          inspection.pendingActionKey === "continue" ||
                          inspection.primaryActionLabel ===
                            "正在继续下一段 bounded batch",
                        remainingMs(),
                      );
                    if (!thirdSessionMultiHopPendingStep.matched) {
                      throw new Error(
                        "Electron click-through smoke 未观察到 real-ready third-session 第二跳 continuation handoff。",
                      );
                    }
                    stages.real_ready_third_session_multi_hop_pending_seen = true;
                    details.third_session_multi_hop_pending_label =
                      thirdSessionMultiHopPendingStep.inspection.primaryActionLabel ||
                      "";
                    publishProgress(thirdSessionMultiHopPendingStep.inspection);

                    const thirdSessionMultiHopResultStep =
                      await waitForRecoverySmokeState(
                        windowRef,
                        (inspection) =>
                          inspection.pendingActionKey === "" &&
                          (inspection.notice !== thirdSessionMultiHopNotice ||
                            inspection.recoveryLaneVisible ||
                            inspection.recoveryOutcomeActive ||
                            inspection.currentEndingLabel !==
                              thirdSessionResultStep.inspection.currentEndingLabel ||
                            inspection.currentSessionLoopLabel !==
                              thirdSessionResultStep.inspection.currentSessionLoopLabel ||
                            inspection.sessionId !== thirdSessionMultiHopId),
                        remainingMs(),
                      );
                    if (!thirdSessionMultiHopResultStep.matched) {
                      throw new Error(
                        "Electron click-through smoke 未观察到 real-ready third-session 第二跳结果。",
                      );
                    }
                    stages.real_ready_third_session_multi_hop_result_seen = true;
                    details.third_session_multi_hop_notice =
                      thirdSessionMultiHopResultStep.inspection.notice || "";
                    details.third_session_multi_hop_result_kind =
                      classifyReadyContinuationResult(
                        thirdSessionMultiHopResultStep.inspection,
                      );
                    if (
                      details.third_session_multi_hop_result_kind ===
                      "recovery-lane"
                    ) {
                      return await runRecoveryLaneClickThroughFlow(
                        thirdSessionMultiHopResultStep.inspection,
                      );
                    }
                    if (
                      details.third_session_multi_hop_result_kind ===
                      "continuation-ready"
                    ) {
                      stages.real_ready_third_session_multi_hop_boundary_seen =
                        true;
                    }
                    publishProgress(thirdSessionMultiHopResultStep.inspection);
                    return {
                      success: true,
                      stages,
                      details,
                      finalInspection:
                        thirdSessionMultiHopResultStep.inspection || null,
                    };
                  }
                  return {
                    success: true,
                    stages,
                    details,
                    finalInspection: thirdSessionResultStep.inspection || null,
                  };
                }
                return {
                  success: true,
                  stages,
                  details,
                  finalInspection: secondCycleResultStep.inspection || null,
                };
              }
              return {
                success: true,
                stages,
                details,
                finalInspection: restartedResultStep.inspection || null,
              };
            }
            return {
              success: true,
              stages,
              details,
              finalInspection: terminalResultStep.inspection || null,
            };
          }
          return {
            success: true,
            stages,
            details,
            finalInspection: continuationInspection || null,
          };
        }
        previousNotice = continuationInspection.notice || "";
        previousSessionId = continuationInspection.sessionId || "";
      }
      stages.real_ready_multi_hop_boundary_seen = true;
      return {
        success: true,
        stages,
        details,
        finalInspection: continuationInspection || null,
      };
    }
    if (details.ready_recovery_attempts >= maxReadyRecoveryAttempts) {
      throw new Error(
        "Electron click-through smoke 在 real-Ollama ready 主线里多次 rerun 后仍未进入 recovery lane。",
      );
    }
    const preRerunSessionId = step.inspection.sessionId || "";
    const primaryClicked = await executeRecoverySmokeAction(
      windowRef,
      "clickPrimaryAction",
    );
    if (!primaryClicked) {
      throw new Error("Electron click-through smoke 未能触发 ready 主线下一步动作。");
    }
    details.ready_recovery_attempts += 1;
    publishProgress(step.inspection);
    const rerunStep = await waitForRecoverySmokeState(
      windowRef,
      (inspection) =>
        (Boolean(preRerunSessionId) && inspection.sessionId !== preRerunSessionId) ||
        inspection.recoveryHandoffActive,
      remainingMs(),
    );
    if (!rerunStep.matched) {
      throw new Error("Electron click-through smoke 未观察到 real ready rerun 已切入新的同源链。");
    }
    publishProgress(rerunStep.inspection);
  }
}

async function runElectronShell() {
  const options = parseCliArgs(process.argv.slice(2));
  const serviceState = await ensureLocalService(options);
  const targetUrl = buildSmokeTargetUrl(options);
  const windowRef = new BrowserWindow({
    width: 1280,
    height: 800,
    minWidth: 1024,
    minHeight: 700,
    show: !options.smokeMode,
    autoHideMenuBar: true,
    title: WINDOW_TITLE,
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
    },
  });
  const smokeState = {
    autoSubmitted: false,
    finalUrl: "",
    pageTitle: "",
  };
  const smokeTimeoutMs =
    options.smokeMode &&
    options.smokeRecoveryClickThrough &&
    options.smokeRealReadyRecovery
      ? REAL_LLM_SMOKE_TIMEOUT_MS
      : options.smokeMode && options.smokeRecoveryClickThrough
      ? RECOVERY_CLICK_THROUGH_SMOKE_TIMEOUT_MS
      : options.smokeMode && smokeAllowsLocalLLM()
        ? REAL_LLM_SMOKE_TIMEOUT_MS
        : SMOKE_TIMEOUT_MS;
  let latestInspection = null;
  let smokeTimeout = null;
  let smokeSettled = false;
  let smokePollTimeout = null;
  let smokeInteractionStarted = false;
  let recoverySmokeProgress = null;

  const smokeReadinessSatisfied = (inspection) => {
    if (options.smokeTargetUrl) {
      if (!inspection.textPreview) {
        return false;
      }
      return (
        !options.smokeReadyText ||
        inspection.textPreview.includes(options.smokeReadyText)
      );
    }
    const highFrequencyShellReady =
      inspection.reactShellReady &&
      inspection.hasPrimaryWorkspace &&
      inspection.hasToken &&
      inspection.hasObserver;
    if (!highFrequencyShellReady) {
      return false;
    }
    if (inspection.hasSessionLoop) {
      return true;
    }
    return (
      inspection.serviceReady &&
      !inspection.livePlaythroughAllowed &&
      inspection.runtimeGateStatus !== ""
    );
  };

  const pollSmokeReadiness = async () => {
    if (
      !options.smokeMode ||
      smokeSettled ||
      smokeInteractionStarted ||
      windowRef.isDestroyed()
    ) {
      return;
    }
    try {
      const currentUrl = windowRef.webContents.getURL();
      const inspection = await inspectLoadedPage(windowRef);
      latestInspection = inspection;
      smokeState.finalUrl = currentUrl;
      smokeState.pageTitle = inspection.title || "";
      if (inspection.reactShellReady) {
        smokeState.autoSubmitted = true;
      }
      if (smokeReadinessSatisfied(inspection)) {
        if (options.smokeRecoveryClickThrough) {
          smokeInteractionStarted = true;
          try {
            const workflowResult = await runRecoveryClickThroughSmoke(
              windowRef,
              smokeTimeoutMs,
              {
                expectProtectiveAbort: options.smokeProtectiveAbort,
                expectContinuationBranch:
                  options.smokeProtectiveAbortProfile === "continuation",
                expectReadyRuntime: options.smokeRealReadyRecovery,
                onProgress(progress) {
                  recoverySmokeProgress = progress;
                },
              },
            );
            latestInspection = workflowResult.finalInspection || inspection;
            await finishSmoke(true, {
              browser_ready: true,
              react_shell_ready: true,
              service_ready: latestInspection.serviceReady,
              runtime_enabled: latestInspection.runtimeEnabled,
              live_playthrough_allowed: latestInspection.livePlaythroughAllowed,
              runtime_gate_status: latestInspection.runtimeGateStatus,
              ollama_ready: latestInspection.ollamaReady,
              shell_notice: latestInspection.notice,
              shell_error: latestInspection.shellError,
              text_preview: latestInspection.textPreview,
              recovery_click_through_requested: true,
              recovery_click_through_profile:
                describeRecoveryClickThroughProfile(options),
              recovery_click_through_success: true,
              recovery_click_through: workflowResult,
            });
          } catch (error) {
            latestInspection = await inspectLoadedPage(windowRef);
            await finishSmoke(false, {
              browser_ready: true,
              react_shell_ready: Boolean(latestInspection.reactShellReady),
              service_ready: Boolean(latestInspection.serviceReady),
              runtime_enabled: Boolean(latestInspection.runtimeEnabled),
              live_playthrough_allowed: Boolean(
                latestInspection.livePlaythroughAllowed,
              ),
              runtime_gate_status: latestInspection.runtimeGateStatus || "",
              ollama_ready: Boolean(latestInspection.ollamaReady),
              shell_notice: latestInspection.notice || "",
              shell_error: latestInspection.shellError || "",
              text_preview: latestInspection.textPreview || "",
              last_error: error instanceof Error ? error.message : String(error),
              recovery_click_through_requested: true,
              recovery_click_through_profile:
                describeRecoveryClickThroughProfile(options),
              recovery_click_through_success: false,
              recovery_click_through_progress: recoverySmokeProgress,
            });
          }
          return;
        }
        await finishSmoke(true, {
          browser_ready: true,
          react_shell_ready: Boolean(inspection.reactShellReady),
          target_route_ready: Boolean(options.smokeTargetUrl),
          target_ready_text: options.smokeReadyText,
          service_ready: options.smokeTargetUrl ? true : inspection.serviceReady,
          runtime_enabled: inspection.runtimeEnabled,
          live_playthrough_allowed: inspection.livePlaythroughAllowed,
          runtime_gate_status: inspection.runtimeGateStatus,
          ollama_ready: inspection.ollamaReady,
          shell_notice: inspection.notice,
          shell_error: inspection.shellError,
          text_preview: inspection.textPreview,
        });
        return;
      }
    } catch (error) {
      latestInspection = {
        shellError: error instanceof Error ? error.message : String(error),
        textPreview: "",
      };
    }
    if (!smokeSettled) {
      smokePollTimeout = setTimeout(() => {
        void pollSmokeReadiness();
      }, 500);
    }
  };

  const finishSmoke = async (success, extra = {}) => {
    if (!options.smokeMode || smokeSettled) {
      return;
    }
    smokeSettled = true;
    if (smokeTimeout) {
      clearTimeout(smokeTimeout);
      smokeTimeout = null;
    }
    if (smokePollTimeout) {
      clearTimeout(smokePollTimeout);
      smokePollTimeout = null;
    }
    const screenshotPayload = await captureSmokeScreenshot(
      windowRef,
      options.smokeScreenshotPath,
    );
    const screenshotSucceeded =
      !options.smokeScreenshotPath || screenshotPayload.screenshot_captured;
    const finalSuccess = success && screenshotSucceeded;
    const payload = {
      mode: "electron-smoke-json",
      success: finalSuccess,
      host: options.host,
      port: options.port,
      target_url: targetUrl,
      final_url: smokeState.finalUrl,
      page_title: smokeState.pageTitle,
      health_url: serviceState.healthUrl,
      service_python: serviceState.servicePython,
      service_owned_by_wrapper: serviceState.owned,
      auto_submitted: smokeState.autoSubmitted,
      ...extra,
      ...screenshotPayload,
    };
    if (!screenshotSucceeded && !payload.last_error) {
      payload.last_error = "Electron smoke screenshot capture failed.";
    }
    if (options.smokeRealReadyRecovery) {
      payload.recovery_post_clearance_continuation_rehit_verifier =
        buildReadyRecoveryPostClearanceContinuationRehitVerifier({
          workflowResult: extra.recovery_click_through || null,
          workflowProgress: extra.recovery_click_through_progress || null,
          latestInspection,
          lastError: extra.last_error || "",
        });
      payload.recovery_post_clearance_continuation_pending_verifier =
        buildReadyRecoveryPostClearanceContinuationPendingVerifier({
          workflowResult: extra.recovery_click_through || null,
          workflowProgress: extra.recovery_click_through_progress || null,
          latestInspection,
          lastError: extra.last_error || "",
        });
    }
    await stopOwnedService();
    emitSmokePayload(payload, options.smokeOutputPath);
    app.exit(finalSuccess ? 0 : 1);
  };

  windowRef.webContents.on("did-finish-load", async () => {
    const currentUrl = windowRef.webContents.getURL();
    const inspection = await inspectLoadedPage(windowRef);
    latestInspection = inspection;
    smokeState.finalUrl = currentUrl;
    smokeState.pageTitle = inspection.title || "";
    if (inspection.reactShellReady) {
      smokeState.autoSubmitted = true;
    }
    if (options.smokeMode && smokeReadinessSatisfied(inspection)) {
      if (options.smokeRecoveryClickThrough) {
        smokeInteractionStarted = true;
        try {
          const workflowResult = await runRecoveryClickThroughSmoke(
            windowRef,
            smokeTimeoutMs,
            {
              expectProtectiveAbort: options.smokeProtectiveAbort,
              expectContinuationBranch:
                options.smokeProtectiveAbortProfile === "continuation",
              expectReadyRuntime: options.smokeRealReadyRecovery,
              onProgress(progress) {
                recoverySmokeProgress = progress;
              },
            },
          );
          latestInspection = workflowResult.finalInspection || inspection;
          await finishSmoke(true, {
            browser_ready: true,
            react_shell_ready: true,
            service_ready: latestInspection.serviceReady,
            runtime_enabled: latestInspection.runtimeEnabled,
            live_playthrough_allowed: latestInspection.livePlaythroughAllowed,
            runtime_gate_status: latestInspection.runtimeGateStatus,
            ollama_ready: latestInspection.ollamaReady,
            shell_notice: latestInspection.notice,
            shell_error: latestInspection.shellError,
            text_preview: latestInspection.textPreview,
            recovery_click_through_requested: true,
            recovery_click_through_profile:
              describeRecoveryClickThroughProfile(options),
            recovery_click_through_success: true,
            recovery_click_through: workflowResult,
          });
        } catch (error) {
          latestInspection = await inspectLoadedPage(windowRef);
          await finishSmoke(false, {
            browser_ready: true,
            react_shell_ready: Boolean(latestInspection.reactShellReady),
            service_ready: Boolean(latestInspection.serviceReady),
            runtime_enabled: Boolean(latestInspection.runtimeEnabled),
            live_playthrough_allowed: Boolean(
              latestInspection.livePlaythroughAllowed,
            ),
            runtime_gate_status: latestInspection.runtimeGateStatus || "",
            ollama_ready: Boolean(latestInspection.ollamaReady),
            shell_notice: latestInspection.notice || "",
            shell_error: latestInspection.shellError || "",
            text_preview: latestInspection.textPreview || "",
            last_error: error instanceof Error ? error.message : String(error),
            recovery_click_through_requested: true,
            recovery_click_through_profile:
              describeRecoveryClickThroughProfile(options),
            recovery_click_through_success: false,
            recovery_click_through_progress: recoverySmokeProgress,
          });
        }
        return;
      }
      await finishSmoke(true, {
        browser_ready: true,
        react_shell_ready: Boolean(inspection.reactShellReady),
        target_route_ready: Boolean(options.smokeTargetUrl),
        target_ready_text: options.smokeReadyText,
        service_ready: options.smokeTargetUrl ? true : inspection.serviceReady,
        runtime_enabled: inspection.runtimeEnabled,
        live_playthrough_allowed: inspection.livePlaythroughAllowed,
        runtime_gate_status: inspection.runtimeGateStatus,
        ollama_ready: inspection.ollamaReady,
        shell_notice: inspection.notice,
        shell_error: inspection.shellError,
        text_preview: inspection.textPreview,
      });
      return;
    }
    if (options.smokeMode) {
      void pollSmokeReadiness();
    }
  });

  windowRef.webContents.on("did-fail-load", async (_event, errorCode, errorDescription) => {
    await finishSmoke(false, {
      browser_ready: false,
      last_error: `did-fail-load(${errorCode}): ${errorDescription}`,
      service_logs: ownedServiceLogs,
    });
  });

  if (options.smokeMode) {
    smokeTimeout = setTimeout(async () => {
      await finishSmoke(false, {
        browser_ready: false,
        react_shell_ready: Boolean(
          latestInspection && latestInspection.reactShellReady,
        ),
        service_ready: Boolean(latestInspection && latestInspection.serviceReady),
        runtime_enabled: Boolean(
          latestInspection && latestInspection.runtimeEnabled,
        ),
        live_playthrough_allowed: Boolean(
          latestInspection && latestInspection.livePlaythroughAllowed,
        ),
        runtime_gate_status: latestInspection
          ? latestInspection.runtimeGateStatus || ""
          : "",
        ollama_ready: Boolean(latestInspection && latestInspection.ollamaReady),
        last_error: options.smokeTargetUrl
          ? "Electron smoke 未在超时前加载目标 workspace 页面。"
          : "Electron smoke 未在超时前加载 supervised review shell 页面。",
        shell_notice: latestInspection ? latestInspection.notice || "" : "",
        shell_error: latestInspection ? latestInspection.shellError || "" : "",
        text_preview: latestInspection ? latestInspection.textPreview || "" : "",
        recovery_click_through_requested: options.smokeRecoveryClickThrough,
        recovery_click_through_profile:
          describeRecoveryClickThroughProfile(options),
        recovery_click_through_success: false,
        recovery_click_through_progress: recoverySmokeProgress,
        service_logs: ownedServiceLogs,
      });
    }, smokeTimeoutMs);
  }

  await windowRef.loadURL(targetUrl);
}

app.on("before-quit", (event) => {
  if (stoppingForQuit) {
    shuttingDown = true;
    return;
  }
  if (!ownedServiceProcess) {
    shuttingDown = true;
    return;
  }
  event.preventDefault();
  shuttingDown = true;
  stoppingForQuit = true;
  stopOwnedService().finally(() => {
    app.quit();
  });
});

app.on("window-all-closed", async () => {
  if (!shuttingDown) {
    app.quit();
  }
});

app.whenReady().then(runElectronShell).catch(async (error) => {
  await stopOwnedService();
  if (parseCliArgs(process.argv.slice(2)).smokeMode) {
    emitSmokePayload(
      {
        mode: "electron-smoke-json",
        success: false,
        last_error: error instanceof Error ? error.message : String(error),
        service_logs: ownedServiceLogs,
      },
      parseCliArgs(process.argv.slice(2)).smokeOutputPath,
    );
    app.exit(1);
    return;
  }
  dialog.showErrorBox(
    WINDOW_TITLE,
    error instanceof Error ? error.message : String(error),
  );
  app.exit(1);
});
