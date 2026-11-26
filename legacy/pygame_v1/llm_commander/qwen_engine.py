# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-fc141316efce88cea5fb
import os
import threading
import queue
from typing import Optional

try:
    try:  # the CUDA build of llama-cpp-python needs the pip-installed NVIDIA DLLs on the search path
        from brain.llm.engine import _add_cuda_dll_dirs
        _add_cuda_dll_dirs()
    except Exception:
        pass
    from llama_cpp import Llama
    LLAMA_AVAILABLE = True
except Exception:  # ImportError, or RuntimeError when llama.dll or its CUDA DLLs cannot be loaded
    LLAMA_AVAILABLE = False

class QwenEngine:
    """
    Local LLM inference wrapper using llama_cpp for the Qwen model.
    Supports background execution via a dedicated worker thread.
    """
    def __init__(self, model_path: str = "models/qwen2.5-3b-instruct-q4_k_m.gguf", n_ctx: int = 4096, n_threads: int = 6, n_gpu_layers: int = -1) -> None:
        self.use_fallback = not LLAMA_AVAILABLE
        self.llm = None
        
        if not self.use_fallback:
            try:
                if not os.path.isabs(model_path):
                    model_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), model_path)
                
                if os.path.exists(model_path):
                    self.llm = Llama(
                        model_path=model_path,
                        n_ctx=n_ctx,
                        n_threads=n_threads,
                        n_gpu_layers=n_gpu_layers,
                        flash_attn=True,  # Qwen2 on CUDA emits garbage without it in llama-cpp-python 0.2.77
                        verbose=False
                    )
                else:
                    print(f"Warning: Model not found at {model_path}. Using fallback.")
                    self.use_fallback = True
            except Exception as e:
                print(f"Error loading model: {e}. Using fallback.")
                self.use_fallback = True
        else:
            print("llama_cpp not installed. Using fallback.")

        self._request_queue: queue.Queue = queue.Queue()
        self._response_queue: queue.Queue = queue.Queue()
        self._running: bool = False
        self._thread: Optional[threading.Thread] = None
        self._latest_response: Optional[str] = None
        self._lock = threading.Lock()

    def generate(self, system_prompt: str, user_message: str, max_tokens: int = 128, temperature: float = 0.3) -> str:
        """
        Generate a response synchronously.
        """
        if self.use_fallback:
            return "Fallback response: The commander advises to hold the line."

        prompt = f"<|im_start|>system\n{system_prompt}<|im_end|>\n<|im_start|>user\n{user_message}<|im_end|>\n<|im_start|>assistant\n"
        
        try:
            output = self.llm( # type: ignore
                prompt,
                max_tokens=max_tokens,
                temperature=temperature,
                stop=["<|im_end|>"]
            )
            return output["choices"][0]["text"].strip()
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f"Error during generation: {e}")
            return "Error during generation."

    def start_background_loop(self) -> None:
        """
        Starts a daemon thread to process generation requests in the background.
        """
        if self._running:
            return
            
        self._running = True
        self._thread = threading.Thread(target=self._worker_loop, daemon=True)
        self._thread.start()

    def stop_background_loop(self) -> None:
        """
        Stops the background processing loop.
        """
        self._running = False
        if self._thread:
            self._thread.join(timeout=1.0)

    def _worker_loop(self) -> None:
        while self._running:
            try:
                system_prompt, user_message, max_tokens, temperature = self._request_queue.get(timeout=0.1)
                
                response = self.generate(system_prompt=system_prompt, user_message=user_message, max_tokens=max_tokens, temperature=temperature)
                
                with self._lock:
                    self._latest_response = response
                    
                self._request_queue.task_done()
            except queue.Empty:
                continue
            except Exception as e:
                print(f"Error in LLM worker loop: {e}")
                
    def submit_request(self, system_prompt: str, user_message: str, max_tokens: int = 128, temperature: float = 0.3) -> None:
        """
        Enqueue a generation request.
        """
        self._request_queue.put((system_prompt, user_message, max_tokens, temperature))

    def get_latest_response(self) -> Optional[str]:
        """
        Non-blocking poll to get the latest generated response.
        Returns the response and clears it, or None if no new response is ready.
        """
        with self._lock:
            resp = self._latest_response
            self._latest_response = None
            return resp
