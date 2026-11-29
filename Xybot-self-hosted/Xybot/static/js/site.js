document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("[data-copy-target]").forEach(button => {
    button.addEventListener("click", async () => {
      const target = document.getElementById(button.dataset.copyTarget);
      if (!target) return;
      try {
        await navigator.clipboard.writeText(target.textContent);
        const old = button.textContent;
        button.textContent = "Copied!";
        setTimeout(() => button.textContent = old, 1400);
      } catch {
        button.textContent = "Select and copy";
      }
    });
  });

  const fileButtons = document.querySelectorAll(".file-button");
  fileButtons.forEach(button => button.addEventListener("click", () => {
    fileButtons.forEach(b => b.classList.remove("active"));
    button.classList.add("active");
    document.querySelectorAll(".code-pane").forEach(p => p.classList.add("hidden"));
    document.getElementById(button.dataset.file)?.classList.remove("hidden");
  }));

  const copyAll = document.getElementById("copyAll");
  if (copyAll) copyAll.addEventListener("click", async () => {
    const panes = [...document.querySelectorAll(".code-pane")];
    const text = panes.map(p => {
      const name = p.querySelector(".code-pane-top span")?.textContent || "file";
      const code = p.querySelector("pre code")?.textContent || "";
      return `===== ${name} =====\n${code}`;
    }).join("\n\n");
    try {
      await navigator.clipboard.writeText(text);
      copyAll.textContent = "Copied all!";
      setTimeout(() => copyAll.textContent = "Copy all files", 1500);
    } catch { copyAll.textContent = "Copy unavailable"; }
  });

  const addFile = document.getElementById("addCodeFile");
  const filesContainer = document.getElementById("codeFiles");
  if (addFile && filesContainer) addFile.addEventListener("click", () => {
    if (filesContainer.children.length >= 40) return alert("Maximum 40 source files.");
    const entry = document.createElement("div");
    entry.className = "source-file-entry";
    entry.innerHTML = `<label>File path<input name="file_path[]" required placeholder="commands/ping.py"></label>
      <label>File contents<textarea name="file_content[]" required rows="12" spellcheck="false" placeholder="Paste the complete contents of this file here…"></textarea></label>
      <button type="button" class="remove-file text-link">Remove file</button>`;
    filesContainer.appendChild(entry);
  });
  if (filesContainer) filesContainer.addEventListener("click", event => {
    if (event.target.classList.contains("remove-file")) {
      const entries = filesContainer.querySelectorAll(".source-file-entry");
      if (entries.length > 1) event.target.closest(".source-file-entry").remove();
      else alert("At least one source file is required.");
    }
  });

  const zipInput = document.getElementById("zipInput");
  const zipName = document.getElementById("zipName");
  if (zipInput && zipName) zipInput.addEventListener("change", () => {
    zipName.textContent = zipInput.files.length ? zipInput.files[0].name : "No ZIP selected.";
  });
});
