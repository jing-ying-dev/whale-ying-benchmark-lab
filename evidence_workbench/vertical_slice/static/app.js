"use strict";

const form = document.querySelector("#research-form");
const questionInput = document.querySelector("#question");
const urlInput = document.querySelector("#submitted-url");
const submitButton = document.querySelector("#submit-button");
const statusValue = document.querySelector("#status-value");
const statusDetails = document.querySelector("#status-details");
const validationMessage = document.querySelector("#validation-message");
const resultCount = document.querySelector("#result-count");
const emptyResults = document.querySelector("#empty-results");
const evidenceList = document.querySelector("#evidence-list");
const copyButton = document.querySelector("#copy-button");
const copyMessage = document.querySelector("#copy-message");
const markdownFallbackLabel = document.querySelector("#markdown-fallback-label");
const markdownFallback = document.querySelector("#markdown-fallback");

let currentSnapshotId = null;

function addMetadata(container, label, value) {
  const term = document.createElement("dt");
  term.textContent = label;
  const detail = document.createElement("dd");
  detail.textContent = value === null || value === undefined ? "—" : String(value);
  container.append(term, detail);
}

function formatItemCount(count) {
  return `${count} ${count === 1 ? "item" : "items"}`;
}

function resetMarkdownOutput() {
  copyMessage.textContent = "";
  markdownFallback.value = "";
  markdownFallback.hidden = true;
  markdownFallbackLabel.hidden = true;
}

function updateCopyButton() {
  const hasSelection = evidenceList.querySelector(".evidence-selector:checked") !== null;
  copyButton.disabled = !currentSnapshotId || !hasSelection;
}

function handleSelectionChange() {
  resetMarkdownOutput();
  updateCopyButton();
}

function clearResults(message) {
  currentSnapshotId = null;
  evidenceList.replaceChildren();
  resultCount.textContent = formatItemCount(0);
  emptyResults.textContent = message;
  emptyResults.hidden = false;
  resetMarkdownOutput();
  updateCopyButton();
}

function renderStatus(result) {
  statusValue.textContent = `${result.status}: ${result.status_message}`;
  statusDetails.replaceChildren();
  validationMessage.textContent = "";

  if (result.status === "success" || result.status === "no_matches") {
    addMetadata(statusDetails, "Extracted paragraphs", result.paragraph_count);
    addMetadata(statusDetails, "Final URL", result.final_url);
    return;
  }

  if (result.reason_code) {
    addMetadata(statusDetails, "Reason code", result.reason_code);
  }
  if (result.http_status !== null && result.http_status !== undefined) {
    addMetadata(statusDetails, "HTTP status", result.http_status);
  }
  if (result.validation_errors) {
    const messages = Object.values(result.validation_errors).map(String);
    validationMessage.textContent = messages.join(" ");
  }
}

function renderEvidence(items, snapshotId, emptyMessage) {
  evidenceList.replaceChildren();
  resetMarkdownOutput();
  currentSnapshotId = typeof snapshotId === "string" ? snapshotId : null;
  resultCount.textContent = formatItemCount(items.length);
  if (items.length === 0) {
    emptyResults.textContent = emptyMessage;
    emptyResults.hidden = false;
    updateCopyButton();
    return;
  }

  emptyResults.hidden = true;
  for (const item of items) {
    const card = document.createElement("article");
    card.className = "evidence-card";

    const selectorLabel = document.createElement("label");
    selectorLabel.className = "evidence-selection";
    const selector = document.createElement("input");
    selector.className = "evidence-selector";
    selector.type = "checkbox";
    selector.value = String(item.rank);
    selector.addEventListener("change", handleSelectionChange);
    const selectorText = document.createElement("span");
    selectorText.textContent = "Include this paragraph";
    selectorLabel.append(selector, selectorText);

    const heading = document.createElement("h3");
    heading.textContent = `Rank ${item.rank}`;

    const hitLabel = document.createElement("p");
    hitLabel.className = "hit-label";
    hitLabel.textContent = "Retrieved paragraph";

    const paragraph = document.createElement("p");
    paragraph.className = "hit-text";
    paragraph.textContent = item.paragraph_text;

    const metadata = document.createElement("dl");
    metadata.className = "metadata";
    addMetadata(metadata, "Source title", item.source_title);
    addMetadata(metadata, "Original URL", item.original_url);
    addMetadata(metadata, "Final URL", item.final_url);
    addMetadata(metadata, "Paragraph ordinal", item.paragraph_ordinal);

    card.append(selectorLabel, heading, hitLabel, paragraph, metadata);
    evidenceList.append(card);
  }
  updateCopyButton();
}

async function copyMarkdown(markdown) {
  try {
    if (!navigator.clipboard || typeof navigator.clipboard.writeText !== "function") {
      throw new Error("clipboard_unavailable");
    }
    await navigator.clipboard.writeText(markdown);
    resetMarkdownOutput();
    copyMessage.textContent = "The complete Markdown Evidence Slice was copied.";
  } catch (_error) {
    markdownFallback.value = markdown;
    markdownFallback.hidden = false;
    markdownFallbackLabel.hidden = false;
    copyMessage.textContent = "Clipboard access failed. The complete Markdown is available below.";
    markdownFallback.focus();
    markdownFallback.select();
  }
}

copyButton.addEventListener("click", async () => {
  const selectedRanks = Array.from(
    evidenceList.querySelectorAll(".evidence-selector:checked"),
    (element) => Number(element.value),
  );
  if (selectedRanks.length === 0) {
    copyMessage.textContent = "Select at least one evidence paragraph.";
    return;
  }

  copyButton.disabled = true;
  resetMarkdownOutput();
  copyMessage.textContent = "Rendering the Markdown Evidence Slice locally…";
  try {
    const response = await fetch("/api/markdown", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        snapshot_id: currentSnapshotId,
        selected_ranks: selectedRanks,
      }),
    });
    const result = await response.json();
    if (!response.ok || typeof result.markdown !== "string") {
      throw new Error(typeof result.message === "string" ? result.message : "markdown_rejected");
    }
    await copyMarkdown(result.markdown);
  } catch (error) {
    copyMessage.textContent = error.message === "markdown_rejected"
      ? "The Markdown request was rejected. Run the research step again."
      : String(error.message || "The Markdown request could not be completed.");
  } finally {
    updateCopyButton();
  }
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  submitButton.disabled = true;
  statusValue.textContent = "fetching: Fetching, extracting, and retrieving from one URL…";
  statusDetails.replaceChildren();
  validationMessage.textContent = "";
  clearResults("Processing the source…");

  try {
    const response = await fetch("/api/research", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        question: questionInput.value,
        submitted_url: urlInput.value,
      }),
    });
    const result = await response.json();
    if (!response.ok) {
      throw new Error("request_rejected");
    }
    renderStatus(result);
    renderEvidence(
      Array.isArray(result.evidence) ? result.evidence : [],
      result.snapshot_id,
      result.status === "no_matches"
        ? "No extracted paragraph matched the searchable terms in the question."
        : "No evidence paragraphs are available.",
    );
  } catch (_error) {
    statusValue.textContent = "fetch_error: The local request could not be completed.";
    statusDetails.replaceChildren();
    validationMessage.textContent = "Confirm that the local service is running, then try again.";
    clearResults("No searchable paragraphs are available.");
  } finally {
    submitButton.disabled = false;
  }
});
