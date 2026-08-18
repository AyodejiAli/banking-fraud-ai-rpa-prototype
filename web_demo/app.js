// Cache the controls used throughout the simulation.
const select = document.getElementById("transactionSelect");
const runButton = document.getElementById("runButton");
const resetButton = document.getElementById("resetButton");

const stages = [
  document.getElementById("stageAi"),
  document.getElementById("stageDecision"),
  document.getElementById("stageRpa"),
];

// activeRun acts as a cancellation token when Reset is pressed mid-run.
let running = false;
let activeRun = 0;

const wait = (milliseconds) =>
  new Promise((resolve) => setTimeout(resolve, milliseconds));

function euro(value) {
  return new Intl.NumberFormat("en-IE", {
    style: "currency",
    currency: "EUR",
  }).format(value);
}

function selectedTransaction() {
  return TRANSACTIONS[Number(select.value)];
}

function riskCategoryFromScore(score) {
  // These thresholds match the Python notebook and RPA bot.
  if (score >= 0.7) return "HIGH";
  if (score >= 0.3) return "MEDIUM";
  return "LOW";
}

function validateTransaction(transaction) {
  // Stop early if the generated browser data is incomplete or stale.
  if (!transaction || !Number.isFinite(transaction.riskScore)) {
    throw new Error("The selected transaction does not contain a valid risk score.");
  }
  if (riskCategoryFromScore(transaction.riskScore) !== transaction.riskCategory) {
    throw new Error("The transaction risk category does not match its model score.");
  }
}

function classLabel(value) {
  return value === 1 ? "Fraud (Class 1)" : "Legitimate (Class 0)";
}

function populateSelect() {
  // TRANSACTIONS is generated from genuine rows by scripts/build_web_data.py.
  TRANSACTIONS.forEach((transaction, index) => {
    const option = document.createElement("option");
    option.value = index;
    option.textContent =
      `${transaction.transactionId} · ${euro(transaction.amount)} · ` +
      `Actual ${transaction.actualClass === 1 ? "Fraud" : "Legitimate"} · ` +
      `${transaction.riskCategory} risk`;
    select.appendChild(option);
  });
}

function showTransaction(transaction) {
  // Update the summary cards and expandable V1-V28 feature display.
  document.getElementById("amountValue").textContent = euro(transaction.amount);
  document.getElementById("transactionId").textContent =
    transaction.transactionId;
  document.getElementById("actualClass").textContent =
    classLabel(transaction.actualClass);
  document.getElementById("actualClass").className =
    transaction.actualClass === 1 ? "danger" : "success";
  document.getElementById("sourceRow").textContent =
    `Original row ${transaction.sourceRow.toLocaleString()}`;
  document.getElementById("timeValue").textContent =
    `${transaction.time.toLocaleString()} seconds`;
  document.getElementById("amountDetail").textContent = euro(transaction.amount);
  document.getElementById("classDetail").textContent =
    classLabel(transaction.actualClass);

  const featureGrid = document.getElementById("featureGrid");
  featureGrid.innerHTML = "";
  Object.entries(transaction.features).forEach(([name, value]) => {
    const item = document.createElement("div");
    const label = document.createElement("span");
    const content = document.createElement("strong");
    label.textContent = name;
    content.textContent = value;
    item.append(label, content);
    featureGrid.appendChild(item);
  });
}

function setStage(index, state) {
  // Each pipeline stage can be waiting, running, or complete.
  const stage = stages[index];
  stage.classList.remove("running", "complete");
  if (state !== "waiting") stage.classList.add(state);
  stage.querySelector(".stage-status").textContent =
    state === "running"
      ? "Processing"
      : state === "complete"
        ? "Complete"
        : "Waiting";
}

function resetProcess({ cancelRun = true } = {}) {
  // Incrementing activeRun invalidates pending stages after their delay.
  if (cancelRun) {
    activeRun += 1;
    running = false;
    runButton.disabled = false;
    select.disabled = false;
  }
  stages.forEach((_, index) => setStage(index, "waiting"));
  document.getElementById("riskScore").textContent = "0%";
  document.getElementById("riskScore").className = "";
  document.getElementById("caseStatus").textContent = "Waiting";
  document.getElementById("caseStatus").className = "";
  document.getElementById("caseReference").textContent = "—";
  document.getElementById("decisionResult").textContent = "No result yet";
  document.getElementById("decisionResult").className = "decision-result";
  document.getElementById("rpaResult").textContent = "Waiting for AI result";
  document.getElementById("rpaResult").className = "rpa-result";
  document.getElementById("auditLog").className = "empty-log";
  document.getElementById("auditLog").textContent =
    "Run the automation to generate the log.";
  document.getElementById("logCount").textContent = "0 records";
}

function addAudit(stage, action, result) {
  // textContent prevents generated values from being interpreted as HTML.
  const log = document.getElementById("auditLog");
  if (log.classList.contains("empty-log")) {
    log.className = "log-rows";
    log.innerHTML = "";
  }

  const row = document.createElement("div");
  row.className = "log-row";
  const stageCell = document.createElement("span");
  const actionCell = document.createElement("span");
  const resultCell = document.createElement("span");
  stageCell.textContent = stage;
  actionCell.textContent = action;
  resultCell.textContent = result;
  resultCell.className = result === "Completed" ? "log-success" : "log-error";
  row.append(stageCell, actionCell, resultCell);
  log.appendChild(row);
  document.getElementById("logCount").textContent =
    `${log.children.length} records`;
}

function rpaAction(transaction) {
  // Only HIGH risk meets the Python bot's 70% case-creation threshold.
  if (transaction.riskCategory === "HIGH") {
    return {
      status: "Case created",
      reference: `FC-${transaction.sourceRow.toString().padStart(7, "0")}`,
      action: "Create high-priority fraud case and prepare notification",
    };
  }
  if (transaction.riskCategory === "MEDIUM") {
    return {
      status: "No case created",
      reference: "Below RPA threshold",
      action: "Record medium-risk result for analyst monitoring",
    };
  }
  return {
    status: "No case required",
    reference: "Normal processing",
    action: "Record low-risk result and allow normal processing",
  };
}

async function runAutomation() {
  // Run model result, risk decision, and RPA action in sequence.
  if (running) return;
  running = true;
  const runId = ++activeRun;
  runButton.disabled = true;
  select.disabled = true;
  resetProcess({ cancelRun: false });

  const transaction = selectedTransaction();
  try {
    validateTransaction(transaction);

    setStage(0, "running");
    await wait(650);
    if (runId !== activeRun) return;
    setStage(0, "complete");
    document.getElementById("riskScore").textContent =
      `${(transaction.riskScore * 100).toFixed(1)}%`;
    document.getElementById("riskScore").className =
      transaction.riskCategory.toLowerCase();
    addAudit("AI analysis", "Transaction scored by saved model", "Completed");

    setStage(1, "running");
    await wait(650);
    if (runId !== activeRun) return;
    setStage(1, "complete");
    const decision = document.getElementById("decisionResult");
    decision.textContent = `${transaction.riskCategory} RISK`;
    decision.className =
      `decision-result ${transaction.riskCategory.toLowerCase()}`;
    addAudit(
      "Risk decision",
      `Applied thresholds and assigned ${transaction.riskCategory.toLowerCase()} risk`,
      "Completed",
    );

    setStage(2, "running");
    await wait(750);
    if (runId !== activeRun) return;
    setStage(2, "complete");
    const action = rpaAction(transaction);
    document.getElementById("caseStatus").textContent = action.status;
    document.getElementById("caseStatus").className =
      transaction.riskCategory === "HIGH"
        ? "danger"
        : transaction.riskCategory === "MEDIUM"
          ? "medium"
          : "success";
    document.getElementById("caseReference").textContent = action.reference;
    document.getElementById("rpaResult").textContent = action.action;
    addAudit("RPA automation", action.action, "Completed");
    addAudit("RPA automation", "Write immutable audit record", "Completed");
  } catch (error) {
    resetProcess({ cancelRun: false });
    document.getElementById("rpaResult").textContent = error.message;
    document.getElementById("rpaResult").className = "rpa-result error";
    addAudit("Simulation", "Validate linked transaction data", "Failed");
  } finally {
    if (runId === activeRun) {
      running = false;
      runButton.disabled = false;
      select.disabled = false;
    }
  }
}

// Fail visibly if transactions.js was not generated or linked first.
if (typeof TRANSACTIONS === "undefined" || TRANSACTIONS.length === 0) {
  runButton.disabled = true;
  select.disabled = true;
  document.getElementById("rpaResult").textContent =
    "No linked transaction data found. Run python scripts/refresh_simulation.py.";
  document.getElementById("rpaResult").className = "rpa-result error";
} else {
  populateSelect();
  showTransaction(selectedTransaction());
  resetProcess();
}

// Wire controls only after the initial data check and render.
select.addEventListener("change", () => {
  showTransaction(selectedTransaction());
  resetProcess();
});
runButton.addEventListener("click", runAutomation);
resetButton.addEventListener("click", () => resetProcess());