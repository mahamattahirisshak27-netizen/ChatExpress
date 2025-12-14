// Project: Simple Social Multiplayer Game (3-4 players)
// ------------------------------------------------------------
// IMPORTANT FIX (reason you got "Missing semicolon (index.tsx)":
// If your bundler created/expected `index.tsx` but the source is plain JSX
// (no TypeScript syntax), you will get syntax errors. Fix options:
// 1) Rename the file to `index.jsx` (recommended if not using TypeScript).
// 2) If you want to use TypeScript, convert files to proper `.tsx` with types
//    and configure `tsconfig.json` and your bundler.
// This textdoc below uses .jsx filenames. If you have an `index.tsx` in your
// project, rename it to `index.jsx` or replace its contents with a valid TSX file.
// ------------------------------------------------------------

// Project structure (files use .jsx for React components):
// server/
//   package.json
//   server.js
// server/test-server.js   <-- small test to verify server runs
// client/
//   package.json
//   src/index.jsx
//   src/App.jsx
//   src/api.js
//   src/components/Lobby.jsx
//   src/components/Game.jsx
//   src/components/Feed.jsx
//   src/components/Chat.jsx
//   vite.config.js (optional)

/* ========================= server/package.json ========================= */
{
  "name": "social-game-server",
  "version": "1.0.0",
  "main": "server.js",
  "scripts": {
    "start": "node server.js",
    "dev": "nodemon server.js",
    "test:ping": "node test-server.js"
  },
  "dependencies": {
    "cors": "^2.8.5",
    "express": "^4.18.2",
    "socket.io": "^4.8.0"
  },
  "devDependencies": {
    "nodemon": "^2.0.22"
  }
}

/* ========================= server/test-server.js ========================= */
// Small test script: tries to GET /feed and logs result (used by npm run test:ping)
const http = require('http');
const url = 'http://localhost:4000/feed';
http.get(url, res => {
  let data = '';
  res.on('data', chunk => data += chunk);
  res.on('end', () => {
    console.log('STATUS', res.statusCode);
    console.log('BODY', data);
  });
}).on('error', err => {
  console.error('ERROR connecting to server. Is it running? ->', err.message);
});

/* ========================= server/server.js ========================= */
const express = require('express');
const http = require('http');
const { Server } = require('socket.io');
const cors = require('cors');

const app = express();
app.use(cors());
app.use(express.json());

const server = http.createServer(app);
const io = new Server(server, {
  cors: { origin: '*' }
});

// In-memory store (replace with DB for production)
const rooms = {}; // { roomId: { players: {socketId: {name, score}}, state: 'waiting'|'playing', turn: index, actions: [] } }
const feed = []; // simple social feed

app.get('/feed', (req, res) => {
  res.json(feed.slice().reverse());
});

app.post('/feed', (req, res) => {
  const { author, text } = req.body || {};
  const post = { id: Date.now(), author: author || 'Anonymous', text: text || '', ts: new Date().toISOString() };
  feed.push(post);
  // notify all sockets about new post
  io.emit('feed:new', post);
  res.json(post);
});

io.on('connection', socket => {
  console.log('socket connected', socket.id);

  socket.on('room:create', ({ roomId, name }) => {
    if (!roomId) return socket.emit('error', 'roomId required');
    if (!rooms[roomId]) {
      rooms[roomId] = { players: {}, state: 'waiting', playerOrder: [], turn: 0 };
    }
    socket.join(roomId);
    rooms[roomId].players[socket.id] = { name: name || 'Player', score: 0 };
    rooms[roomId].playerOrder.push(socket.id);
    io.to(roomId).emit('room:update', rooms[roomId]);
  });

  socket.on('room:join', ({ roomId, name }) => {
    if (!roomId) return socket.emit('error', 'roomId required');
    if (!rooms[roomId]) {
      socket.emit('error', 'Room not found');
      return;
    }
    if (Object.keys(rooms[roomId].players).length >= 4) {
      socket.emit('error', 'Room is full (max 4)');
      return;
    }
    socket.join(roomId);
    rooms[roomId].players[socket.id] = { name: name || 'Player', score: 0 };
    rooms[roomId].playerOrder.push(socket.id);
    io.to(roomId).emit('room:update', rooms[roomId]);
  });

  socket.on('chat:message', ({ roomId, author, text }) => {
    if (!roomId) return socket.emit('error', 'roomId required');
    io.to(roomId).emit('chat:message', { author: author || 'Anonymous', text: text || '', ts: new Date().toISOString() });
  });

  socket.on('game:start', ({ roomId }) => {
    const room = rooms[roomId];
    if (!room) return;
    room.state = 'playing';
    room.turn = 0;
    // reset scores
    Object.keys(room.players).forEach(id => room.players[id].score = 0);
    io.to(roomId).emit('game:started', room);
    if (room.playerOrder.length > 0) io.to(room.playerOrder[room.turn]).emit('game:yourTurn');
  });

  // Simple action: click to get random points
  socket.on('game:action', ({ roomId }) => {
    const room = rooms[roomId];
    if (!room) return;
    const player = room.players[socket.id];
    if (!player) return;
    // only accept action if it's player's turn
    if (room.playerOrder[room.turn] !== socket.id) {
      socket.emit('error', 'Not your turn');
      return;
    }
    const gained = Math.floor(Math.random() * 10) + 1; // 1..10
    player.score += gained;
    io.to(roomId).emit('game:update', { players: room.players });
    // next turn
    room.turn = (room.turn + 1) % room.playerOrder.length;
    io.to(room.playerOrder[room.turn]).emit('game:yourTurn');
  });

  socket.on('room:leave', ({ roomId }) => {
    leaveRoom(socket, roomId);
  });

  socket.on('disconnect', () => {
    // remove from any rooms
    Object.keys(rooms).forEach(roomId => {
      if (rooms[roomId].players[socket.id]) {
        leaveRoom(socket, roomId);
      }
    });
  });

  function leaveRoom(socket, roomId) {
    const room = rooms[roomId];
    if (!room) return;
    delete room.players[socket.id];
    const idx = room.playerOrder.indexOf(socket.id);
    if (idx !== -1) room.playerOrder.splice(idx, 1);
    socket.leave(roomId);
    // if empty room delete
    if (room.playerOrder.length === 0) delete rooms[roomId];
    else io.to(roomId).emit('room:update', room);
  }
});

const PORT = process.env.PORT || 4000;
server.listen(PORT, () => console.log('Server running on port', PORT));

/* ========================= client/package.json ========================= */
{
  "name": "social-game-client",
  "version": "1.0.0",
  "private": true,
  "dependencies": {
    "react": "18.2.0",
    "react-dom": "18.2.0",
    "socket.io-client": "^4.8.0",
    "axios": "^1.4.0"
  },
  "devDependencies": {
    "vite": "^5.0.0"
  },
  "scripts": {
    "start": "vite",
    "build": "vite build",
    "preview": "vite preview"
  }
}

/* ========================= client/src/index.jsx ========================= */
import React from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';

// Ensure your project's HTML contains a <div id="root"></div>
createRoot(document.getElementById('root')).render(<App />);

/* ========================= client/src/api.js ========================= */
import axios from 'axios';
const API = (base='http://localhost:4000') => ({
  getFeed: () => axios.get(`${base}/feed`).then(r=>r.data),
  postFeed: (author, text) => axios.post(`${base}/feed`, { author, text }).then(r=>r.data),
});
export default API();

/* ========================= client/src/App.jsx ========================= */
import React, { useState, useEffect } from 'react';
import io from 'socket.io-client';
import Lobby from './components/Lobby';
import Game from './components/Game';
import Feed from './components/Feed';
import Chat from './components/Chat';

const SOCKET_URL = 'http://localhost:4000';

export default function App(){
  const [socket, setSocket] = useState(null);
  const [room, setRoom] = useState(null);
  const [name, setName] = useState('Player'+Math.floor(Math.random()*1000));
  const [view, setView] = useState('lobby');

  useEffect(()=>{
    const s = io(SOCKET_URL);
    setSocket(s);
    s.on('room:update', r => setRoom({ ...r }));
    s.on('game:started', r => { setRoom({ ...r }); setView('game'); });
    s.on('game:update', data => setRoom(r => ({ ...r, players: data.players })))
    return ()=> s.disconnect();
  },[]);

  return (
    <div style={{ fontFamily:'Arial, Helvetica, sans-serif', padding:20 }}>
      <header style={{ marginBottom:20 }}>
        <h1>لعبتنا البسيطة — اجتماعية وRealtime</h1>
        <div>الاسم: <input value={name} onChange={e=>setName(e.target.value)} /></div>
      </header>

      <main style={{ display:'grid', gridTemplateColumns:'2fr 1fr', gap:16 }}>
        <section style={{ padding:12, border:'1px solid #ddd', borderRadius:8 }}>
          {view === 'lobby' && <Lobby socket={socket} name={name} />}
          {view === 'game' && <Game socket={socket} room={room} name={name} leave={()=>setView('lobby')} />}

          <div style={{ marginTop:12 }}>
            <button onClick={()=>setView('lobby')}>الغرفة</button>
            <button onClick={()=>setView('game')}>اللعبة</button>
          </div>
        </section>

        <aside style={{ padding:12, border:'1px solid #ddd', borderRadius:8 }}>
          <Feed socket={socket} name={name} />
          <Chat socket={socket} name={name} />
        </aside>
      </main>

      <footer style={{ marginTop:16, color:'#666' }}>ملاحظة: هذا مشروع تعليمي — استبدل التخزين المؤقت وبدّله بقاعدة بيانات عند الإنتاج.</footer>
    </div>
  );
}

/* ========================= client/src/components/Lobby.jsx ========================= */
import React, { useState } from 'react';

export default function Lobby({ socket, name }){
  const [roomId, setRoomId] = useState('room1');

  function create(){
    if(!socket) return alert('Socket not connected');
    socket.emit('room:create', { roomId, name });
  }
  function join(){
    if(!socket) return alert('Socket not connected');
    socket.emit('room:join', { roomId, name });
  }

  return (
    <div>
      <h2>اللوبي — انشئ غرفة أو انضم</h2>
      <div>
        <input value={roomId} onChange={e=>setRoomId(e.target.value)} />
        <button onClick={create}>انشئ</button>
        <button onClick={join}>انضم</button>
      </div>
      <p>الهدف: غرفة 2-4 لاعبين. بعد الانضمام، اضغط "ابدأ" لبدء اللعبة.</p>
      <div style={{ marginTop:10 }}>
        <button onClick={()=>socket && socket.emit('game:start', { roomId })}>ابدأ اللعبة (للمنشئ)</button>
        <button onClick={()=>socket && socket.emit('room:leave', { roomId })}>غادر الغرفة</button>
      </div>
    </div>
  );
}

/* ========================= client/src/components/Game.jsx ========================= */
import React, { useEffect, useState } from 'react';

export default function Game({ socket, room, name, leave }){
  const [messages, setMessages] = useState([]);
  const [yourTurn, setYourTurn] = useState(false);

  useEffect(()=>{
    if(!socket) return;
    socket.on('chat:message', m=> setMessages(ms=>[...ms, m]));
    socket.on('game:yourTurn', ()=> setYourTurn(true));
    return ()=>{
      socket.off('chat:message');
      socket.off('game:yourTurn');
    }
  }, [socket]);

  function action(){
    if(!room || !socket) return;
    // We expect the client to know the roomId. For now use a safe fallback stored in room._id or roomId variable if provided.
    const roomId = room?.id || room?.roomId || 'room1';
    socket.emit('game:action', { roomId });
    setYourTurn(false);
  }

  const players = room?.players || {};

  return (
    <div>
      <h2>اللعبة — وضع بسيط بالتناوب</h2>
      <div style={{ display:'flex', gap:12 }}>
        {Object.keys(players).map(id => (
          <div key={id} style={{ padding:8, border:'1px solid #ccc', borderRadius:6 }}>
            <strong>{players[id].name}</strong>
            <div>نقاط: {players[id].score}</div>
          </div>
        ))}
      </div>

      <div style={{ marginTop:12 }}>
        <div>دورك: {yourTurn ? 'نعم' : 'لا'}</div>
        <button disabled={!yourTurn} onClick={action}>اضغط لكسب نقاط (1-10)</button>
        <button onClick={()=>leave()}>خروج</button>
      </div>

      <div style={{ marginTop:16 }}>
        <h3>سجل الدردشة</h3>
        <div style={{ maxHeight:150, overflow:'auto', border:'1px solid #eee', padding:8 }}>
          {messages.map((m,i)=>(<div key={i}><strong>{m.author}</strong>: {m.text}</div>))}
        </div>
      </div>
    </div>
  );
}

/* ========================= client/src/components/Feed.jsx ========================= */
import React, { useEffect, useState } from 'react';
import API from '../api';

export default function Feed({ socket, name }){
  const [posts, setPosts] = useState([]);
  const [text, setText] = useState('');

  useEffect(()=>{
    API.getFeed().then(setPosts).catch(()=>{});
    if(!socket) return;
    socket.on('feed:new', post => setPosts(p => [post, ...p]));
    return () => socket?.off('feed:new');
  }, [socket]);

  function submit(){
    if(!text) return;
    API.postFeed(name, text).then(p => { setText(''); }).catch(()=>{});
  }

  return (
    <div>
      <h3>الملف الاجتماعي</h3>
      <div>
        <input value={text} onChange={e=>setText(e.target.value)} placeholder="اكتب منشوراً" />
        <button onClick={submit}>نشر</button>
      </div>
      <div style={{ marginTop:8 }}>
        {posts.map(p=> (
          <div key={p.id} style={{ borderBottom:'1px solid #eee', padding:8 }}>
            <strong>{p.author}</strong> <small>{new Date(p.ts).toLocaleString()}</small>
            <div>{p.text}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

/* ========================= client/src/components/Chat.jsx ========================= */
import React, { useEffect, useState } from 'react';

export default function Chat({ socket, name }){
  const [text, setText] = useState('');
  const [messages, setMessages] = useState([]);
  const [roomId, setRoomId] = useState('room1');

  useEffect(()=>{
    if(!socket) return;
    socket.on('chat:message', m=> setMessages(ms=>[...ms, m]));
    return ()=> socket?.off('chat:message');
  }, [socket]);

  function send(){
    if(!text) return;
    socket.emit('chat:message', { roomId, author: name, text });
    setText('');
  }

  return (
    <div style={{ marginTop:12 }}>
      <h4>دردشة الغرفة</h4>
      <div>
        <input value={roomId} onChange={e=>setRoomId(e.target.value)} />
      </div>
      <div style={{ maxHeight:120, overflow:'auto', border:'1px solid #ddd', padding:8 }}>
        {messages.map((m,i)=>(<div key={i}><strong>{m.author}</strong>: {m.text}</div>))}
      </div>
      <div>
        <input value={text} onChange={e=>setText(e.target.value)} placeholder="اكتب رسالة" />
        <button onClick={send}>أرسل</button>
      </div>
    </div>
  );
}


/* ========================= README / Run locally ========================= */
// 1) Server:
// cd server
// npm install
// npm run dev   # during development (auto reload)
// npm start     # to run production-style
// npm run test:ping  # optional test script: tries to GET /feed

// 2) Client (using Vite):
// cd client
// npm install
// npm start

// IMPORTANT: if your build tool complains about index.tsx or a TSX parse error:
// - Rename any `index.tsx` -> `index.jsx` if you are not using TypeScript.
// - Or convert JSX files to TSX and add a proper tsconfig.json.

// Notes:
// - This is a minimal educational example. For production use:
//   * Add persistent DB (Postgres, Mongo)
//   * Add authentication (JWT)
//   * Sanitize inputs, validations, error handling
//   * Use proper roomId handling on client
//   * Use HTTPS/WSS and deploy to a cloud provider

// انتهى الكود — عدّل ما شئت وانا أساعدك في أي توسعة أو نشر.
