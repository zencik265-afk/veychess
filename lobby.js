const socket=io();
const status=document.getElementById('matchStatus');
document.getElementById('createRoom').addEventListener('click',()=>{socket.emit('create_room');});
document.getElementById('joinRoom').addEventListener('click',()=>{const code=document.getElementById('roomCode').value.trim().toUpperCase();if(code.length!==6){alert('6 karakterli oda kodunu gir.');return;}location.href='/play/'+encodeURIComponent(code);});
document.getElementById('findMatch').addEventListener('click',()=>{status.textContent='Rakip aranıyor...';socket.emit('find_match');});
socket.on('room_created',d=>{document.getElementById('createdRoom').innerHTML=`Oda kodun: <b>${d.code}</b> — Kodu arkadaşına gönder. <a href="/play/${d.code}">Masaya git →</a>`;});
socket.on('waiting_match',d=>{status.textContent=d.message;});
socket.on('match_found',d=>{location.href='/play/'+d.code;});
socket.on('error_message',d=>{status.textContent=d.message;});
