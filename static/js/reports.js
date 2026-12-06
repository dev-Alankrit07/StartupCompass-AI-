"use strict";

const printReportButton = document.getElementById("printReport");
const reportPreviewFrame = document.getElementById("reportPreview");

if (printReportButton && reportPreviewFrame) {
    printReportButton.addEventListener("click", () => {
        reportPreviewFrame.contentWindow?.print();
    });
}
