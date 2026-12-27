package ai.orion

import java.net.HttpURLConnection
import java.net.URL
import java.util.Locale
import org.json.JSONArray
import org.json.JSONObject

object Orion {
    const val endpoint = "https://orionai-interface.dev-ryzn.workers.dev/api/"
    val models = linkedMapOf("Flash" to "fast", "Advance" to "smart", "Pime" to "advance", "Magicants" to "mostro", "Infinity" to "infinity")
    data class Turn(val sender: String, val text: String)
    private fun call(path: String, payload: JSONObject? = null): JSONObject {
        val conn = URL(endpoint + path).openConnection() as HttpURLConnection
        conn.connectTimeout = 15000
        conn.readTimeout = 240000
        conn.instanceFollowRedirects = false
        conn.setRequestProperty("User-Agent","OrionNative/0.1")
        try {
            if (payload != null) {
                val bytes = payload.toString().toByteArray(Charsets.UTF_8)
                conn.requestMethod = "POST"
                conn.doOutput = true
                conn.setFixedLengthStreamingMode(bytes.size)
                conn.setRequestProperty("Content-Type","application/json")
                conn.outputStream.use { it.write(bytes) }
            }
            if (conn.responseCode !in 200..299) error("Orion · HTTP " + conn.responseCode)
            return JSONObject(conn.inputStream.bufferedReader(Charsets.UTF_8).use { it.readText() })
        } finally { conn.disconnect() }
    }
    fun detect(): String {
        val local = Locale.getDefault().language.ifBlank { "en" }
        return try {
            val languages = call("locale").getJSONArray("languages")
            (0 until languages.length()).map { languages.getString(it) }
                .firstOrNull { it.substringBefore("-")==local } ?: languages.optString(0,local)
        } catch (_: Exception) { local }
    }
    fun reply(model: String, language: String, turns: List<Turn>): String {
        val rows = JSONArray()
        var budget = 31000
        turns.takeLast(60).asReversed().takeWhile {
            budget -= it.text.length
            budget >= 0
        }.asReversed().forEach { rows.put(JSONObject().put("sender",it.sender).put("text",it.text)) }
        val payload = JSONObject().put("mode","chat").put("key",models.getValue(model))
            .put("language",language).put("history",rows)
        return call("generate",payload).getString("text").trim()
    }
    class Labels(private val table: JSONObject) {
        fun get(tag:String,index:Int): String {
            val row=table.optString(tag.substringBefore("-"),table.getString("en"))
            return row.split("|")[index]
        }
    }
}
