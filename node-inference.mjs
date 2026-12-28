import { textToImage, textToVideo } from "@huggingface/inference";
import {
  profiles,
  mediaModels,
  converse,
  instructions,
  context,
} from "./models.js";
export { profiles, mediaModels };
let token = "",
  engine;
export function disconnect() {
  token = "";
  engine?.interruptGenerate();
}
export const connected = () => !!token;
export function connect(value) {
  if (!/^hf_[A-Za-z0-9]{12,}$/.test(value))
    throw Error("Formato del token non valido.");
  token = value;
}
function failure(status) {
  if ([401, 403].includes(status))
    return "Servizio temporaneamente non disponibile.";
  if (status === 402) return "Crediti Hugging Face insufficienti.";
  if (status === 429)
    return "Limite del provider raggiunto. Attendi prima di riprovare.";
  if ([400, 413, 422].includes(status))
    return "Richiesta non accettata. Riduci il testo o cambia modello.";
  return "Servizio temporaneamente non disponibile. Riprova o cambia modello.";
}
async function cloud(body, signal) {
  const res = await fetch("https://router.huggingface.co/v1/chat/completions", {
    method: "POST",
    headers: {
      Authorization: "Bearer " + token,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
    signal,
    redirect: "error",
  });
  if (!res.ok) throw Error(failure(res.status));
  const choice = (await res.json()).choices?.[0];
  const answer = choice?.message?.content?.trim();
  if (!answer)
    throw Error(
      "Nessuna risposta completa. Riprova con una richiesta più breve.",
    );
  return (
    answer +
    (choice.finish_reason === "length"
      ? "\n\n*Limite di risposta raggiunto. Chiedi di continuare.*"
      : "")
  );
}
export async function generate(options) {
  const { mode, key, language, history, progress, signal } = options;
  if (!token) throw Error("Servizio di sviluppo non configurato.");
  if (mode === "chat")
    return converse({
      ...options,
      call: (body) =>
        cloud(
          {
            ...body,
            model: {
              fast: "deepseek-ai/DeepSeek-V4.1-Flash",
              smart: "Qwen/Qwen4-35B-A3B",
              advance: "deepseek-ai/DeepSeek-V4-Pro",
              mostro: "moonshotai/Kimi-K2.7-Code",
              infinity: "deepseek-ai/DeepSeek-V4-Pro",
            }[
              Object.keys(profiles).find(
                (k) => profiles[k].model === body.model,
              )
            ],
          },
          signal,
        ),
    });
  const video = mode === "video";
  progress(video ? "Wan · generazione video" : "FLUX · generazione immagine");
  try {
    const args = {
      accessToken: token,
      model: mediaModels[mode],
      provider: "fal-ai",
      inputs: history.at(-1).text + (options.guide ? "\n" + options.guide : ""),
    };
    const blob = await (video ? textToVideo : textToImage)(args, { signal });
    if (
      !blob?.size ||
      !(video ? /^video\/(mp4|webm)/ : /^image\/(png|jpeg|webp)/).test(
        blob.type,
      )
    )
      throw Error();
    return { blob, text: video ? "Video generato" : "Immagine generata" };
  } catch (e) {
    throw Error(failure(e.response?.status ?? e.httpResponse?.status));
  }
}
