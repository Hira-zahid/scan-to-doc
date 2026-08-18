(function () {
  "use strict";

  // Same-origin by default (Flask serves this frontend). Change this if
  // the frontend is ever hosted separately from the API.
  const API_BASE = "";

  const fileInput = document.getElementById("fileInput");
  const languageSelect = document.getElementById("languageSelect");
  const dropzone = document.getElementById("dropzone");
  const dropzoneEmpty = document.getElementById("dropzoneEmpty");
  const thumbnailsHeader = document.getElementById("thumbnailsHeader");
  const thumbnailsEl = document.getElementById("thumbnails");
  const selectionHint = document.getElementById("selectionHint");
  const clearAllBtn = document.getElementById("clearAllBtn");
  const convertBtn = document.getElementById("convertBtn");
  const stepper = document.getElementById("stepper");

  const loadingState = document.getElementById("loadingState");
  const loadingMessage = document.getElementById("loadingMessage");
  const errorState = document.getElementById("errorState");
  const errorMessage = document.getElementById("errorMessage");
  const dismissErrorBtn = document.getElementById("dismissErrorBtn");
  const resultState = document.getElementById("resultState");
  const textPreview = document.getElementById("textPreview");
  const retryTranslationBtn = document.getElementById("retryTranslationBtn");
  const retryStatus = document.getElementById("retryStatus");
  const downloadBtn = document.getElementById("downloadBtn");
  const startOverBtn = document.getElementById("startOverBtn");
  const confettiLayer = document.getElementById("confettiLayer");

  const DOCX_MIME =
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
  const STEP_ORDER = ["add", "convert", "download"];
  const LOADING_MESSAGES = [
    "Reading your images…",
    "Straightening pages…",
    "Extracting text…",
    "Building your Word document…",
  ];

  /** @type {{file: File, previewUrl: string}[]} */
  let selectedImages = [];
  let generatedBlobUrl = null;
  let generatedFilename = "scan-to-doc.docx";
  let loadingMessageTimer = null;
  let lastTargetLang = "";
  let lastOriginalPages = [];

  async function loadLanguages() {
    try {
      const response = await fetch(`${API_BASE}/api/languages`);
      if (!response.ok) return;
      const data = await response.json();
      (data.languages || []).forEach(({ code, name }) => {
        const option = document.createElement("option");
        option.value = code;
        option.textContent = name;
        languageSelect.appendChild(option);
      });
    } catch (_) {
      // Language list is a nice-to-have; if it fails to load, the
      // "Original text" option still works fine on its own.
    }
  }

  function addFiles(fileList) {
    const files = Array.from(fileList || []).filter((f) =>
      f.type.startsWith("image/")
    );
    for (const file of files) {
      selectedImages.push({ file, previewUrl: URL.createObjectURL(file) });
    }
    renderThumbnails();
  }

  function removeImage(index) {
    const [removed] = selectedImages.splice(index, 1);
    if (removed) {
      URL.revokeObjectURL(removed.previewUrl);
    }
    renderThumbnails();
  }

  function moveImage(index, delta) {
    const newIndex = index + delta;
    if (newIndex < 0 || newIndex >= selectedImages.length) return;
    const [item] = selectedImages.splice(index, 1);
    selectedImages.splice(newIndex, 0, item);
    renderThumbnails();
  }

  function clearAll() {
    selectedImages.forEach((item) => URL.revokeObjectURL(item.previewUrl));
    selectedImages = [];
    renderThumbnails();
  }

  function renderThumbnails() {
    thumbnailsEl.innerHTML = "";

    selectedImages.forEach((item, index) => {
      const thumb = document.createElement("div");
      thumb.className = "thumb";

      const img = document.createElement("img");
      img.src = item.previewUrl;
      img.alt = `Selected image ${index + 1}`;
      thumb.appendChild(img);

      const badge = document.createElement("span");
      badge.className = "order-badge";
      badge.textContent = String(index + 1);
      thumb.appendChild(badge);

      const removeBtn = document.createElement("button");
      removeBtn.className = "remove-btn";
      removeBtn.type = "button";
      removeBtn.setAttribute("aria-label", `Remove image ${index + 1}`);
      removeBtn.textContent = "×";
      removeBtn.addEventListener("click", () => removeImage(index));
      thumb.appendChild(removeBtn);

      const reorderBar = document.createElement("div");
      reorderBar.className = "reorder-bar";

      const moveLeftBtn = document.createElement("button");
      moveLeftBtn.className = "reorder-btn";
      moveLeftBtn.type = "button";
      moveLeftBtn.textContent = "‹";
      moveLeftBtn.setAttribute("aria-label", `Move image ${index + 1} earlier`);
      moveLeftBtn.disabled = index === 0;
      moveLeftBtn.addEventListener("click", () => moveImage(index, -1));
      reorderBar.appendChild(moveLeftBtn);

      const moveRightBtn = document.createElement("button");
      moveRightBtn.className = "reorder-btn";
      moveRightBtn.type = "button";
      moveRightBtn.textContent = "›";
      moveRightBtn.setAttribute("aria-label", `Move image ${index + 1} later`);
      moveRightBtn.disabled = index === selectedImages.length - 1;
      moveRightBtn.addEventListener("click", () => moveImage(index, 1));
      reorderBar.appendChild(moveRightBtn);

      thumb.appendChild(reorderBar);

      thumbnailsEl.appendChild(thumb);
    });

    const count = selectedImages.length;
    const hasImages = count > 0;

    dropzoneEmpty.classList.toggle("hidden", hasImages);
    thumbnailsHeader.classList.toggle("hidden", !hasImages);

    selectionHint.textContent = `${count} image${count === 1 ? "" : "s"} selected`;

    convertBtn.disabled = count === 0;

    updateStepper("add");
  }

  function updateStepper(currentStepKey) {
    const currentIndex = STEP_ORDER.indexOf(currentStepKey);
    const items = stepper.querySelectorAll(".step");
    items.forEach((el, i) => {
      el.classList.remove("active", "done");
      if (i < currentIndex) el.classList.add("done");
      else if (i === currentIndex) el.classList.add("active");
    });
  }

  function showState(state) {
    loadingState.classList.add("hidden");
    errorState.classList.add("hidden");
    resultState.classList.add("hidden");
    stopLoadingMessages();

    if (state === "loading") {
      loadingState.classList.remove("hidden");
      startLoadingMessages();
      updateStepper("convert");
    }
    if (state === "error") {
      errorState.classList.remove("hidden");
      updateStepper("add");
    }
    if (state === "result") {
      resultState.classList.remove("hidden");
      updateStepper("download");
      launchConfetti();
    }
    if (state === null) {
      updateStepper("add");
    }
  }

  function startLoadingMessages() {
    let i = 0;
    loadingMessage.textContent = LOADING_MESSAGES[0];
    loadingMessageTimer = window.setInterval(() => {
      i = (i + 1) % LOADING_MESSAGES.length;
      loadingMessage.style.opacity = "0";
      window.setTimeout(() => {
        loadingMessage.textContent = LOADING_MESSAGES[i];
        loadingMessage.style.opacity = "1";
      }, 200);
    }, 1600);
  }

  function stopLoadingMessages() {
    if (loadingMessageTimer) {
      window.clearInterval(loadingMessageTimer);
      loadingMessageTimer = null;
    }
  }

  function showError(message) {
    errorMessage.textContent = message;
    showState("error");
  }

  function base64ToBlob(base64, mimeType) {
    const byteChars = atob(base64);
    const byteNumbers = new Array(byteChars.length);
    for (let i = 0; i < byteChars.length; i++) {
      byteNumbers[i] = byteChars.charCodeAt(i);
    }
    return new Blob([new Uint8Array(byteNumbers)], { type: mimeType });
  }

  function renderTextPreview(pages) {
    textPreview.innerHTML = "";
    const showLabels = pages.length > 1;

    pages.forEach((pageText, index) => {
      const p = document.createElement("p");

      if (showLabels) {
        const label = document.createElement("span");
        label.className = "page-label";
        label.textContent = `Image ${index + 1}`;
        p.appendChild(label);
      }

      const trimmed = (pageText || "").trim();
      if (trimmed) {
        p.appendChild(document.createTextNode(trimmed));
      } else {
        const empty = document.createElement("span");
        empty.className = "page-empty";
        empty.textContent = "No text was found in this image.";
        p.appendChild(empty);
      }

      textPreview.appendChild(p);
    });
  }

  function launchConfetti() {
    const colors = ["#4f46e5", "#7c3aed", "#34d399", "#f59e0b", "#ec4899"];
    const pieceCount = 36;

    for (let i = 0; i < pieceCount; i++) {
      const piece = document.createElement("span");
      piece.className = "confetti-piece";
      piece.style.left = `${Math.random() * 100}vw`;
      piece.style.background = colors[i % colors.length];
      piece.style.animationDuration = `${1.6 + Math.random() * 1.2}s`;
      piece.style.animationDelay = `${Math.random() * 0.3}s`;
      piece.style.transform = `rotate(${Math.random() * 360}deg)`;
      confettiLayer.appendChild(piece);
      piece.addEventListener("animationend", () => piece.remove());
    }
  }

  function resetForNewConversion() {
    clearAll();

    if (generatedBlobUrl) {
      URL.revokeObjectURL(generatedBlobUrl);
      generatedBlobUrl = null;
    }

    loadingState.classList.add("hidden");
    errorState.classList.add("hidden");
    resultState.classList.add("hidden");
    updateStepper("add");

    lastTargetLang = "";
    lastOriginalPages = [];
    retryTranslationBtn.classList.add("hidden");
    retryStatus.classList.add("hidden");

    fileInput.value = "";
  }

  function applyConversionResult(data, targetLang) {
    generatedFilename = data.filename || generatedFilename;
    const blob = base64ToBlob(data.docx_base64, DOCX_MIME);
    if (generatedBlobUrl) URL.revokeObjectURL(generatedBlobUrl);
    generatedBlobUrl = URL.createObjectURL(blob);

    textPreview.classList.toggle("rtl", !!data.is_rtl);
    renderTextPreview(data.pages || []);

    lastTargetLang = targetLang;
    lastOriginalPages = data.original_pages || [];
    retryTranslationBtn.classList.toggle("hidden", !targetLang);
    retryStatus.classList.add("hidden");
    retryStatus.classList.remove("error");
  }

  async function convertImages() {
    if (selectedImages.length === 0) return;

    showState("loading");
    convertBtn.disabled = true;

    const targetLang = languageSelect.value;
    const formData = new FormData();
    selectedImages.forEach((item) => {
      formData.append("images", item.file, item.file.name);
    });
    if (targetLang) {
      formData.append("target_lang", targetLang);
    }

    try {
      const response = await fetch(`${API_BASE}/api/convert`, {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        let message = "Something went wrong while converting your images.";
        try {
          const data = await response.json();
          if (data && data.error) message = data.error;
        } catch (_) {
          // Response wasn't JSON; fall back to the default message.
        }
        showError(message);
        return;
      }

      const data = await response.json();
      applyConversionResult(data, targetLang);

      showState("result");
    } catch (err) {
      showError(
        "Couldn't reach the server. Please check your connection and try again."
      );
    } finally {
      convertBtn.disabled = selectedImages.length === 0;
    }
  }

  async function retryTranslation() {
    if (!lastTargetLang || lastOriginalPages.length === 0) return;

    retryTranslationBtn.disabled = true;
    retryTranslationBtn.textContent = "🔄 Retranslating…";
    retryStatus.classList.add("hidden");

    try {
      const response = await fetch(`${API_BASE}/api/translate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          pages: lastOriginalPages,
          target_lang: lastTargetLang,
        }),
      });

      if (!response.ok) {
        let message = "Retry failed. Please try again.";
        try {
          const data = await response.json();
          if (data && data.error) message = data.error;
        } catch (_) {
          // Response wasn't JSON; fall back to the default message.
        }
        retryStatus.textContent = message;
        retryStatus.classList.remove("hidden");
        retryStatus.classList.add("error");
        return;
      }

      const data = await response.json();
      applyConversionResult(data, lastTargetLang);
      launchConfetti();
    } catch (err) {
      retryStatus.textContent =
        "Couldn't reach the server. Please check your connection and try again.";
      retryStatus.classList.remove("hidden");
      retryStatus.classList.add("error");
    } finally {
      retryTranslationBtn.disabled = false;
      retryTranslationBtn.textContent = "🔄 Translation looks off? Try again";
    }
  }

  function downloadResult() {
    if (!generatedBlobUrl) return;
    const a = document.createElement("a");
    a.href = generatedBlobUrl;
    a.download = generatedFilename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  }

  fileInput.addEventListener("change", (e) => addFiles(e.target.files));
  clearAllBtn.addEventListener("click", clearAll);
  convertBtn.addEventListener("click", convertImages);
  dismissErrorBtn.addEventListener("click", () => showState(null));
  downloadBtn.addEventListener("click", downloadResult);
  startOverBtn.addEventListener("click", resetForNewConversion);
  retryTranslationBtn.addEventListener("click", retryTranslation);

  ["dragenter", "dragover"].forEach((evt) => {
    dropzone.addEventListener(evt, (e) => {
      e.preventDefault();
      dropzone.classList.add("dragover");
    });
  });

  ["dragleave", "dragend"].forEach((evt) => {
    dropzone.addEventListener(evt, () => dropzone.classList.remove("dragover"));
  });

  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    addFiles(e.dataTransfer.files);
  });

  // Prevent an accidental drop outside the dropzone from navigating the
  // whole page away to the dropped file.
  ["dragover", "drop"].forEach((evt) => {
    window.addEventListener(evt, (e) => e.preventDefault());
  });

  updateStepper("add");
  renderThumbnails();
  loadLanguages();
})();
