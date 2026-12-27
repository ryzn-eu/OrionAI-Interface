package ai.orion

import android.app.Activity
import android.graphics.Color
import android.os.Bundle
import android.view.*
import android.widget.*
import kotlin.concurrent.thread
import org.json.JSONObject

class MainActivity: Activity(){
    private val turns=mutableListOf<Orion.Turn>()
    private fun dp(value:Int)=(value*resources.displayMetrics.density).toInt()
    override fun onCreate(savedInstanceState:Bundle?){
        super.onCreate(savedInstanceState)
        val prefs=getSharedPreferences("orion",MODE_PRIVATE)
        val labels=Orion.Labels(JSONObject(assets.open("labels.json").bufferedReader().use{it.readText()}))
        val root=LinearLayout(this).apply{
            orientation=LinearLayout.VERTICAL
            setBackgroundColor(Color.rgb(15,16,27))
            setPadding(dp(14),dp(15),dp(14),dp(14))
        }
        root.setOnApplyWindowInsetsListener { view,insets ->
            if(android.os.Build.VERSION.SDK_INT>=30){
                val padding=insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.ime())
                view.setPadding(dp(14)+padding.left,dp(8)+padding.top,dp(14)+padding.right,dp(10)+padding.bottom)
            }
            insets
        }
        fun flex()=LinearLayout.LayoutParams(0,-2,1f)
        fun text(s:String)=TextView(this).apply{
            text=s;textSize=17f;setTextColor(Color.WHITE);setPadding(dp(12),dp(12),dp(12),dp(12));setTextIsSelectable(true)
        }
        val model=Spinner(this).apply{
            adapter=ArrayAdapter(this@MainActivity,android.R.layout.simple_spinner_dropdown_item,Orion.models.keys.toList())
        }
        val language=EditText(this).apply{hint="ISO";setSingleLine();setText(prefs.getString("language",""));setEms(4)}
        val clear=Button(this).apply{isAllCaps=false}
        val send=Button(this).apply{isAllCaps=false;setTextColor(Color.rgb(201,182,255))}
        val input=EditText(this).apply{maxLines=5;minLines=2;setHorizontallyScrolling(false)}
        val messages=LinearLayout(this).apply{orientation=LinearLayout.VERTICAL}
        val scroll=ScrollView(this).apply{addView(messages)}
        fun append(value:String,human:Boolean){
            messages.addView(text(value).apply{
                setBackgroundColor(if(human) Color.rgb(53,44,86) else Color.rgb(25,26,44))
            },LinearLayout.LayoutParams(-1,-2).apply{bottomMargin=dp(10)})
            scroll.post{scroll.fullScroll(View.FOCUS_DOWN)}
        }
        fun update(){
            val tag=language.text.toString().trim()
            clear.text=labels.get(tag,0)
            send.text=labels.get(tag,19)
            input.hint=labels.get(tag,17)
        }
        root.addView(text("Orion AI   ·   Horizon").apply{setTextColor(Color.rgb(192,174,255));textSize=22f})
        root.addView(LinearLayout(this).apply{gravity=Gravity.CENTER_VERTICAL;addView(model,flex());addView(language);addView(clear)})
        root.addView(scroll,LinearLayout.LayoutParams(-1,0,1f))
        root.addView(LinearLayout(this).apply{gravity=Gravity.CENTER_VERTICAL;addView(input,flex());addView(send)})
        setContentView(root)
        language.setOnFocusChangeListener{_,focused->if(!focused)update()}
        clear.setOnClickListener{messages.removeAllViews();turns.clear();input.setText("")}
        send.setOnClickListener{
            val prompt=input.text.toString().trim()
            val tag=language.text.toString().trim()
            if(prompt.isBlank())return@setOnClickListener
            if(!Regex("[a-zA-Z]{2,3}(-[a-zA-Z]{2,4})*").matches(tag)){language.error="it, en, ro, zh-Hant…";return@setOnClickListener}
            if(prompt.length>31000){input.error="Max 31000";return@setOnClickListener}
            prefs.edit().putString("language",tag).apply()
            val selected=model.selectedItem.toString()
            listOf(send,clear,input,model,language).forEach{it.isEnabled=false}
            append(prompt,true);input.setText("");send.text="…"
            val history=turns+Orion.Turn("user",prompt)
            thread{
                val result=runCatching{Orion.reply(selected,tag,history)}
                runOnUiThread{
                    if(isDestroyed)return@runOnUiThread
                    result.onSuccess{
                        turns.add(history.last());turns.add(Orion.Turn("ai",it))
                        append("Orion $selected\n\n"+it,false)
                    }.onFailure{messages.removeViewAt(messages.childCount-1);input.setText(prompt);Toast.makeText(this,it.message,Toast.LENGTH_LONG).show()}
                    listOf(send,clear,input,model,language).forEach{it.isEnabled=true}
                    update()
                }
            }
        }
        update()
        if(language.text.isBlank())thread{
            val value=Orion.detect()
            runOnUiThread{if(!isDestroyed&&language.text.isBlank()){language.setText(value);update()}}
        }
    }
}
