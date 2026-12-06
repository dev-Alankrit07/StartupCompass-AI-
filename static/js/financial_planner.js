document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll(".delete-expense").forEach((button) => {
        button.addEventListener("click", (event) => {
            if (!window.confirm("Delete this expense record? This cannot be undone.")) {
                event.preventDefault();
            }
        });
    });

    const printButton = document.getElementById("printFinancials");
    if (printButton) {
        printButton.addEventListener("click", () => window.print());
    }
});
