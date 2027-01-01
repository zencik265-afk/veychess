const socket=io();const box=document.getElementById("messages");const form=document.getElementById("chatform");const input=document.getElementById("message");
function add(m){const d=document.createElement("div");d.className="msg";const b=document.createElement("b");b.textContent=m.username;const s=document.createElement("span");s.textContent=m.body;const t=document.createElement("small");t.textContent=m.time||"";d.append(b,s,t);box.appendChild(d);box.scrollTop=box.scrollHeight;}
socket.on("chat_message",add);form.addEventListener("submit",e=>{e.preventDefault();const body=input.value.trim();if(body){socket.emit("chat_message",{body});input.value="";}});
box.scrollTop=box.scrollHeight;
