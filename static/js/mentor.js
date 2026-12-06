(() => {
    const messageForm = document.getElementById("messageForm");
    const messageList = document.getElementById("messageList");
    const messageInput = document.getElementById("mentor-message");
    const count = document.getElementById("characterCount");
    const errorBox = document.getElementById("chatError");
    const sendButton = document.getElementById("sendMessage");
    const loading = document.getElementById("loadingIndicator");

    function setError(message) {
        if (!errorBox) return;
        errorBox.textContent = message;
        errorBox.hidden = !message;
    }

    function makeMessage(message, role) {
        const article = document.createElement("article");
        article.className = `chat-message message-${role}`;

        const header = document.createElement("header");
        const author = document.createElement("strong");
        author.textContent = role === "assistant" ? "Mentor" : "You";
        header.append(author);

        if (role === "assistant") {
            const source = document.createElement("span");
            const isAi = message.source === "ai";
            source.className = `message-source ${isAi ? "source-ai" : "source-local"}`;
            source.textContent = message.source_label || (isAi ? "AI-generated" : "Local guidance — not AI");
            header.append(source);

            const copy = document.createElement("button");
            copy.type = "button";
            copy.className = "copy-answer";
            copy.textContent = "Copy";
            copy.setAttribute("aria-label", "Copy mentor response");
            copy.addEventListener("click", async () => {
                try {
                    await navigator.clipboard.writeText(message.content);
                    copy.textContent = "Copied";
                } catch {
                    setError("Could not copy this response. Select and copy its text instead.");
                }
            });
            header.append(copy);
        }

        const timestamp = document.createElement("time");
        timestamp.dateTime = new Date().toISOString();
        timestamp.textContent = new Intl.DateTimeFormat(undefined, {
            day: "2-digit",
            month: "short",
            hour: "2-digit",
            minute: "2-digit",
        }).format(new Date());
        header.append(timestamp);

        const content = document.createElement("p");
        content.className = "message-content";
        content.textContent = message.content;
        article.append(header, content);
        return article;
    }

    function addMessage(message) {
        const welcome = messageList.querySelector(".chat-welcome");
        if (welcome) welcome.remove();
        messageList.append(makeMessage(message, message.role));
        messageList.scrollTop = messageList.scrollHeight;
    }

    document.querySelectorAll(".delete-conversation").forEach((button) => {
        button.closest("form").addEventListener("submit", (event) => {
            if (!window.confirm("Delete this conversation and its saved messages? This cannot be undone.")) {
                event.preventDefault();
            }
        });
    });

    document.querySelectorAll(".copy-answer").forEach((button) => {
        button.addEventListener("click", async () => {
            const content = button.closest(".chat-message").querySelector(".message-content");
            try {
                await navigator.clipboard.writeText(content.textContent);
                button.textContent = "Copied";
            } catch {
                setError("Could not copy this response. Select and copy its text instead.");
            }
        });
    });

    if (!messageForm) return;

    messageInput.addEventListener("input", () => {
        count.textContent = String(messageInput.value.length);
    });

    messageInput.addEventListener("keydown", (event) => {
        if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
            event.preventDefault();
            messageForm.requestSubmit();
        }
    });

    messageForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const message = messageInput.value.trim();
        if (!message) {
            setError("Enter a question before sending.");
            messageInput.focus();
            return;
        }
        if (message.length > 2000) {
            setError("Keep each message to 2,000 characters or fewer.");
            return;
        }

        setError("");
        sendButton.disabled = true;
        loading.hidden = false;
        try {
            const response = await fetch(messageForm.dataset.endpoint, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": document.querySelector('meta[name="csrf-token"]').content,
                },
                body: JSON.stringify({ message }),
            });
            let result;
            try {
                result = await response.json();
            } catch {
                throw new Error("The server returned an unreadable response. Reload the page and try again.");
            }
            if (!response.ok) {
                throw new Error(result.error || "The message could not be sent. Please try again.");
            }
            addMessage(result.user_message);
            addMessage(result.assistant_message);
            messageInput.value = "";
            count.textContent = "0";
            messageInput.focus();
        } catch (error) {
            setError(error.message || "A network error prevented sending your message. Check your connection and try again.");
        } finally {
            sendButton.disabled = false;
            loading.hidden = true;
        }
    });

    messageList?.scrollTo(0, messageList.scrollHeight);
})();
