
document.addEventListener("DOMContentLoaded", () => {
    const printButton = document.getElementById("printResults");

    if (printButton) {
        printButton.addEventListener("click", () => {
            window.print();
        });
    }
});
