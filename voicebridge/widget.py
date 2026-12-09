"""Browser widget powered by the official Vocal Bridge JavaScript SDK."""

from __future__ import annotations

import json

from voicebridge import VoiceToken


def render_widget(token: VoiceToken) -> str:
    payload = json.dumps(token.as_dict()).replace("<", "\\u003c")
    return f"""
<div id="vb-root" style="font-family:-apple-system,system-ui,sans-serif;
  min-height:430px;padding:20px;border:1px solid #d9d9df;border-radius:14px;
  color:#222;background:#fff">Loading Vocal Bridge…</div>
<script type="module">
import React, {{ useEffect, useMemo, useState }} from 'https://esm.sh/react@18';
import ReactDOM from 'https://esm.sh/react-dom@18/client';
import {{ VocalBridge, ConnectionState }} from 'https://esm.sh/@vocalbridgeai/sdk@0.1.1';

const e = React.createElement;
const TOKEN = {payload};
const tokenProvider = async () => ({{
  url: TOKEN.connection_url,
  token: TOKEN.token,
  room_name: TOKEN.session_name,
  participant_identity: 'united-voicebridge-user',
  expires_in: 3600,
  agent_mode: TOKEN.agent_mode,
}});

function VoiceUI() {{
  const bridge = useMemo(() => new VocalBridge({{
    auth: {{tokenProvider}},
    participantName: 'United VoiceBridge User',
    debug: false,
  }}), []);
  const [state, setState] = useState(ConnectionState.Disconnected);
  const [transcript, setTranscript] = useState([]);
  const [error, setError] = useState(null);
  const disconnected = state === ConnectionState.Disconnected;
  const busy = state === ConnectionState.Connecting ||
    state === ConnectionState.WaitingForAgent;

  useEffect(() => {{
    const handleState = (nextState) => setState(nextState);
    const handleTranscript = (entry) =>
      setTranscript((items) => [...items, entry]);
    const handleError = (nextError) => setError(nextError);
    bridge.on('connectionStateChanged', handleState);
    bridge.on('transcript', handleTranscript);
    bridge.on('error', handleError);
    const offAgent = bridge.onAIAgentQuery(async (query) => {{
      const response = await fetch('http://127.0.0.1:8781/vocalbridge/query', {{
        method: 'POST',
        headers: {{'Content-Type': 'application/json'}},
        body: JSON.stringify({{query, session_id: TOKEN.session_name}}),
      }});
      if (!response.ok) {{
        throw new Error(`DSPy endpoint failed: ${{response.status}}`);
      }}
      const data = await response.json();
      return data.response;
    }});
    return () => {{
      bridge.off('connectionStateChanged', handleState);
      bridge.off('transcript', handleTranscript);
      bridge.off('error', handleError);
      offAgent();
      bridge.disconnect();
    }};
  }}, [bridge]);

  useEffect(() => {{
    const view = document.getElementById('transcript');
    if (view) view.scrollTop = view.scrollHeight;
  }}, [transcript]);

  return e('div', null,
    e('div', {{style:{{display:'flex',gap:'12px',alignItems:'center',marginBottom:'14px'}}}},
      e('button', {{
        onClick: () => disconnected ? bridge.connect() : bridge.disconnect(),
        disabled: busy,
        style:{{padding:'11px 18px',border:0,borderRadius:'9px',fontWeight:700,
          cursor:busy?'wait':'pointer',color:'white',
          background:disconnected?'#4f46e5':'#dc2626'}},
      }}, disconnected ? 'Connect microphone' : 'Disconnect'),
      e('span', {{style:{{fontFamily:'monospace',color:'#666'}}}}, state),
    ),
    error && e('div', {{style:{{color:'#b91c1c',background:'#fee2e2',padding:'10px',
      borderRadius:'8px',marginBottom:'12px'}}}}, error.message),
    e('div', {{style:{{color:'#555',marginBottom:'10px'}}}},
      'Agent audio plays automatically. Your microphone is live while connected.'),
    e('div', {{id:'transcript',style:{{height:'290px',overflowY:'auto',padding:'14px',
      background:'#f8fafc',borderRadius:'10px',lineHeight:1.6}}}},
      transcript.length === 0
        ? e('div', {{style:{{color:'#999',fontStyle:'italic'}}}},
            'Live user and agent transcript will appear here…')
        : transcript.map((item, index) => e('div', {{key:index}},
            e('strong', {{style:{{color:item.role === 'user' ? '#4f46e5' : '#059669',
              marginRight:'8px'}}}}, item.role), item.text))
    )
  );
}}

function App() {{
  return e(VoiceUI);
}}

const root = document.getElementById('vb-root');
root.innerHTML = '';
ReactDOM.createRoot(root).render(e(App));
</script>
"""
