/**
 * Kyvex Universal API Gateway - Cloudflare Workers Edition
 * Supports all models, parameters, and features
 */

// ==============================================================================
// CONFIGURATION & CONSTANTS
// ==============================================================================
const API_URL = "https://kyvex.ai/api/v1/ai/stream";

const MODEL_MAP = {
  // Shortcuts / IDs
  "1": "kyvex",
  "2": "claude-sonnet-4.5",
  "3": "gpt-5",
  "4": "gemini-2.5-pro",
  "5": "grok-4",
  "6": "gemini-imagen-4",
  // Name matching
  "kyvex": "kyvex",
  "claude": "claude-sonnet-4.5",
  "sonnet": "claude-sonnet-4.5",
  "gpt5": "gpt-5",
  "gpt-5": "gpt-5",
  "gemini": "gemini-2.5-pro",
  "grok": "grok-4",
  "imagen": "gemini-imagen-4",
  "default": "kyvex"
};

// ==============================================================================
// HELPER FUNCTIONS
// ==============================================================================
function generateBrowserId() {
  return 'BRWS-' + Array.from({length: 32}, () => 
    Math.floor(Math.random() * 16).toString(16)
  ).join('');
}

function strToBool(val) {
  if (!val) return false;
  return String(val).toLowerCase() === 'true' || val === '1' || 
         val === 'on' || val === 'yes';
}

function cleanToken(text) {
  if (!text) return "";
  text = text.replace(/\\n/g, '\n').replace(/\\t/g, '\t');
  text = text.replace(/^"|"$/g, '');
  text = text.replace(/\\"/g, '"');
  return text;
}

// ==============================================================================
// IMAGEN SPECIFIC HANDLER
// ==============================================================================
async function processImagenSpecific(params) {
  const headers = {
    "accept": "application/json, text/plain, */*",
    "accept-language": "en-US,en;q=0.9",
    "content-type": "application/json",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
  };

  const browserId = generateBrowserId();
  
  const payload = {
    model: "gemini-imagen-4",
    prompt: params.prompt || '',
    webSearch: false,
    generateImage: true,
    reasoning: false,
    files: [],
    inputAudio: "",
    autoRoute: false
  };

  let fullResponse = "";
  let images = [];

  try {
    const response = await fetch(API_URL, {
      method: 'POST',
      headers: {
        ...headers,
        'Cookie': `browserId=${browserId}`
      },
      body: JSON.stringify(payload)
    });

    if (!response.ok) {
      return {
        success: false,
        error_code: response.status,
        message: await response.text()
      };
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';

      for (let line of lines) {
        line = line.trim();
        if (!line || line.startsWith(':')) continue;
        if (line.startsWith('data:')) line = line.substring(5).trim();
        if (line === '[DONE]') break;

        let chunk = line;
        try {
          if (line.startsWith('{') || line.startsWith('[')) {
            const data = JSON.parse(line);
            if (typeof data === 'object') {
              if (data.token) chunk = data.token;
              else if (data.content) chunk = data.content;
              
              if (data.imageUrl) images.push({ type: "url", data: data.imageUrl });
              if (data.imageBase64) images.push({ type: "base64", data: data.imageBase64 });
            }
          } else if (line.startsWith('"') && line.endsWith('"')) {
            chunk = JSON.parse(line);
          }
        } catch (e) {
          // Continue with raw chunk
        }

        // Regex fallback for images
        const b64Match = chunk.match(/base64,([A-Za-z0-9+/=]+)/);
        if (b64Match) images.push({ type: "base64", data: b64Match[1] });
        
        const urlMatch = chunk.match(/(https:\/\/[^\s'")]+)/);
        if (urlMatch && (urlMatch[1].includes('api/files') || 
            /\.(png|jpg|jpeg)$/i.test(urlMatch[1]))) {
          images.push({ type: "url", data: urlMatch[1] });
        }

        fullResponse += cleanToken(chunk);
      }
    }

    return {
      success: true,
      meta: {
        model: "gemini-imagen-4",
        web_search: false,
        generated_image: true,
        reasoning: false
      },
      response: fullResponse.trim(),
      thought: "",
      images: images
    };

  } catch (error) {
    return { success: false, message: error.message };
  }
}

// ==============================================================================
// CORE PROCESSING
// ==============================================================================
async function processKyvexRequest(params) {
  const headers = {
    "accept": "application/json, text/plain, */*",
    "accept-language": "en-US,en;q=0.9",
    "content-type": "application/json",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
  };

  const browserId = generateBrowserId();

  const modelInput = (params.model || 'kyvex').toLowerCase();
  const selectedModel = MODEL_MAP[modelInput] || modelInput;

  // Route to imagen handler if needed
  if (selectedModel === "gemini-imagen-4") {
    return await processImagenSpecific(params);
  }

  let generateImage = strToBool(params.image);
  if (selectedModel === "gemini-imagen-4") generateImage = true;

  const payload = {
    prompt: params.prompt || '',
    model: selectedModel,
    webSearch: strToBool(params.web),
    generateImage: generateImage,
    reasoning: strToBool(params.reasoning),
    autoRoute: strToBool(params.auto),
    inputAudio: "",
    files: []
  };

  let fullResponse = "";
  let fullThought = "";
  let images = [];
  let currentMode = "response";

  try {
    const response = await fetch(API_URL, {
      method: 'POST',
      headers: {
        ...headers,
        'Cookie': `browserId=${browserId}`
      },
      body: JSON.stringify(payload)
    });

    if (!response.ok) {
      return {
        success: false,
        error_code: response.status,
        message: await response.text()
      };
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';

      for (let line of lines) {
        line = line.trim();
        if (!line || line.startsWith(':')) continue;
        if (line.startsWith('data:')) line = line.substring(5).trim();
        if (line === '[DONE]') break;

        let data;
        try {
          data = JSON.parse(line);
        } catch (e) {
          continue;
        }

        if (typeof data === 'object' && data !== null) {
          if (data.status === 'error') {
            return { success: false, message: data.message || "Unknown error" };
          }

          let content = "";
          if (data.token !== undefined) {
            content = data.token || "";
          } else if (typeof data.content === 'string') {
            content = data.content;
          }

          if (data.imageBase64) images.push({ type: "base64", data: data.imageBase64 });
          if (data.imageUrl) images.push({ type: "url", data: data.imageUrl });

          if (content.includes('<think>')) {
            currentMode = "think";
            content = content.replace('<think>', '');
          }
          if (content.includes('</think>')) {
            currentMode = "response";
            content = content.replace('</think>', '');
          }

          const token = cleanToken(content);
          if (currentMode === "think") {
            fullThought += token;
          } else {
            fullResponse += token;
          }
        } else if (typeof data === 'string') {
          fullResponse += cleanToken(data);
        }
      }
    }

    return {
      success: true,
      meta: {
        model: selectedModel,
        web_search: payload.webSearch,
        generated_image: payload.generateImage,
        reasoning: payload.reasoning
      },
      response: fullResponse.trim(),
      thought: fullThought.trim(),
      images: images
    };

  } catch (error) {
    return { success: false, message: error.message };
  }
}

// ==============================================================================
// CORS HEADERS
// ==============================================================================
function corsHeaders() {
  return {
    'Access-Control-Allow-Origin': '*',
    'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type',
  };
}

// ==============================================================================
// MAIN WORKER
// ==============================================================================
export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    
    // Handle CORS preflight
    if (request.method === 'OPTIONS') {
      return new Response(null, { headers: corsHeaders() });
    }

    // Root endpoint
    if (url.pathname === '/' && request.method === 'GET') {
      return new Response(JSON.stringify({
        status: "Online",
        info: "Kyvex Universal API Gateway - Cloudflare Workers",
        endpoints: {
          chat: `${url.origin}/chat/get?prompt=hi&model=gpt-5`,
          models: `${url.origin}/models`
        }
      }), {
        headers: { 'Content-Type': 'application/json', ...corsHeaders() }
      });
    }

    // Models endpoint
    if (url.pathname === '/models' && request.method === 'GET') {
      const uniqueModels = [...new Set(Object.values(MODEL_MAP))];
      return new Response(JSON.stringify({
        success: true,
        models: uniqueModels,
        map: MODEL_MAP
      }), {
        headers: { 'Content-Type': 'application/json', ...corsHeaders() }
      });
    }

    // Chat endpoint
    if (url.pathname === '/chat/get') {
      let params = {};

      if (request.method === 'GET') {
        // Parse query parameters
        for (const [key, value] of url.searchParams) {
          params[key] = value;
        }
      } else if (request.method === 'POST') {
        const contentType = request.headers.get('content-type') || '';
        if (contentType.includes('application/json')) {
          params = await request.json();
        } else if (contentType.includes('application/x-www-form-urlencoded')) {
          const formData = await request.formData();
          for (const [key, value] of formData) {
            params[key] = value;
          }
        }
      }

      if (!params.prompt) {
        return new Response(JSON.stringify({
          success: false,
          message: "Missing 'prompt' parameter."
        }), {
          status: 400,
          headers: { 'Content-Type': 'application/json', ...corsHeaders() }
        });
      }

      const result = await processKyvexRequest(params);
      const status = result.success ? 200 : 500;

      return new Response(JSON.stringify(result), {
        status: status,
        headers: { 'Content-Type': 'application/json', ...corsHeaders() }
      });
    }

    // 404 for unknown routes
    return new Response(JSON.stringify({
      success: false,
      message: "Endpoint not found"
    }), {
      status: 404,
      headers: { 'Content-Type': 'application/json', ...corsHeaders() }
    });
  }
};
