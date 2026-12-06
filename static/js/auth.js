(() => {
    document.querySelectorAll(".password-toggle").forEach((button) => {
        button.addEventListener("click", () => {
            const input = document.getElementById(button.dataset.passwordTarget);
            if (!input) return;
            const shouldShow = input.type === "password";
            input.type = shouldShow ? "text" : "password";
            button.textContent = shouldShow ? "Hide" : "Show";
            button.setAttribute("aria-pressed", String(shouldShow));
            button.setAttribute(
                "aria-label",
                `${shouldShow ? "Hide" : "Show"} ${input.labels?.[0]?.textContent || "password"}`
            );
        });
    });

    const deleteForm = document.getElementById("deleteAccountForm");
    deleteForm?.addEventListener("submit", (event) => {
        if (!window.confirm("Permanently delete this account and all of its StartupCompass data? This cannot be undone.")) {
            event.preventDefault();
        }
    });
})();
