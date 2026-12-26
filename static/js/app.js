(() => {
  const form = document.getElementById("process-form");
  const fileInput = document.getElementById("video-file");
  const dropZone = document.getElementById("drop-zone");
  if (!form || !fileInput || !dropZone) return;

  const selectedFile = document.getElementById("selected-file");
  const prompt = document.getElementById("file-prompt");
  const submitButton = document.getElementById("submit-button");
  const submitLabel = document.getElementById("submit-label");
  const processingMessage = document.getElementById("processing-message");
  const reelOptions = document.getElementById("reel-options");
  const resolutionField = document.getElementById("resolution-field");
  const resolutionHint = document.getElementById("resolution-hint");
  const maxBytes = Number(document.body.dataset.maxUploadBytes || 0);

  const showFile = (file) => {
    selectedFile.textContent = file ? `${file.name} · ${(file.size / (1024 * 1024)).toFixed(2)} MB` : "";
    prompt.textContent = file ? "Video selected" : "Drop your video here";
  };

  fileInput.addEventListener("change", () => showFile(fileInput.files[0]));
  for (const eventName of ["dragenter", "dragover"]) {
    dropZone.addEventListener(eventName, (event) => {
      event.preventDefault();
      dropZone.classList.add("is-dragover");
    });
  }
  for (const eventName of ["dragleave", "drop"]) {
    dropZone.addEventListener(eventName, (event) => {
      event.preventDefault();
      dropZone.classList.remove("is-dragover");
    });
  }
  dropZone.addEventListener("drop", (event) => {
    const [file] = event.dataTransfer.files;
    if (!file) return;
    const transfer = new DataTransfer();
    transfer.items.add(file);
    fileInput.files = transfer.files;
    showFile(file);
  });

  const updateMode = () => {
    const isReels = form.querySelector('input[name="mode"]:checked')?.value === "reels";
    reelOptions.hidden = !isReels;
    resolutionField.hidden = isReels;
    resolutionHint.hidden = isReels;
  };
  form.querySelectorAll('input[name="mode"]').forEach((radio) => radio.addEventListener("change", updateMode));
  updateMode();

  form.addEventListener("submit", (event) => {
    const file = fileInput.files[0];
    if (!file) {
      event.preventDefault();
      fileInput.focus();
      return;
    }
    if (maxBytes && file.size > maxBytes) {
      event.preventDefault();
      selectedFile.textContent = "This video is larger than the configured upload limit.";
      selectedFile.classList.add("error-text");
      return;
    }
    submitButton.disabled = true;
    submitButton.classList.add("is-loading");
    submitLabel.textContent = "Processing video…";
    processingMessage.hidden = false;
  });
})();
