document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll(".delete-confirm").forEach((button) => {
        button.addEventListener("click", (event) => {
            const isPersona = button.textContent.toLowerCase().includes("delete");
            const message = isPersona
                ? "Delete this customer profile? This cannot be undone."
                : "Remove this assumption? This cannot be undone.";
            if (!window.confirm(message)) {
                event.preventDefault();
            }
        });
    });
});
