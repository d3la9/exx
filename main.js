function initChatbot(rootId, toggleId, inputId, sendBtnId, repliesId) {
    const root = document.getElementById(rootId);
    if(!root) return;
    const toggle = document.getElementById(toggleId);
    const body = root.querySelector(".chatbot-body");
    const input = document.getElementById(inputId);
    const sendBtn = document.getElementById(sendBtnId);
    const replies = document.getElementById(repliesId);

    // Toggle chatbot visibility
    toggle.addEventListener("click", () => {
        if(!body) return;
        body.style.display = (body.style.display === "none" || body.style.display === "") ? "flex" : "none";
    });

    // Send message function
    const sendMessage = () => {
        const msg = input.value.trim();
        if(!msg) return;

        // Show user message
        const p = document.createElement("p");
        p.textContent = "💬 " + msg;
        replies.appendChild(p);
        replies.scrollTop = replies.scrollHeight;

        // Send to backend
        fetch("/chatbot", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ msg: msg })
        })
        .then(res => res.json())
        .then(data => {
            const reply = document.createElement("p");
            reply.textContent = "🤖 " + data.reply;
            replies.appendChild(reply);
            replies.scrollTop = replies.scrollHeight;
            input.value = "";
        })
        .catch(err => {
            const reply = document.createElement("p");
            reply.textContent = "🤖 Error contacting server.";
            replies.appendChild(reply);
            replies.scrollTop = replies.scrollHeight;
        });
    };

    // Event listeners
    sendBtn.addEventListener("click", sendMessage);
    input.addEventListener("keypress", function(e){ if(e.key === "Enter") sendMessage(); });
}

document.addEventListener("DOMContentLoaded", function() {
    initChatbot("userChatbot", "userChatbotToggle", "userChatMsg", "userSendChat", "userChatReplies");
});
