package ai.orion

import java.awt.*
import java.awt.event.*
import java.util.prefs.Preferences
import javax.swing.*
import javax.swing.border.EmptyBorder
import org.json.JSONObject
import kotlin.concurrent.thread

private val bg=Color(15,16,27)
private val ink=Color(241,238,255)
private val violet=Color(190,166,255)

fun main(args:Array<String>){
    if(args.firstOrNull()=="--check"){
        println(Orion.reply("Flash","it",listOf(Orion.Turn("user","Rispondi con il nome del progetto Orion."))))
        return
    }
    EventQueue.invokeLater { window() }
}
private fun window(){
    val prefs=Preferences.userRoot().node("ai/orion")
    val labels=Orion.Labels(JSONObject(Orion::class.java.getResourceAsStream("/labels.json")!!.bufferedReader().use{it.readText()}))
    val frame=JFrame("Orion AI · Horizon")
    frame.defaultCloseOperation=JFrame.EXIT_ON_CLOSE
    val root=JPanel(BorderLayout(12,14)).apply{background=bg;border=EmptyBorder(18,18,18,18)}
    frame.contentPane=root
    val model=JComboBox(Orion.models.keys.toTypedArray())
    val lang=JTextField(prefs.get("language",""),7).apply{toolTipText="ISO 639 · it, en, ro, pt-BR, …"}
    val clear=JButton()
    val send=JButton()
    val head=JPanel(FlowLayout(FlowLayout.LEADING,10,6)).apply{
        background=bg
        add(JLabel("Orion AI").apply{foreground=violet;font=Font("SansSerif",Font.BOLD,22)})
        add(model);add(JLabel("🌐").apply{foreground=ink});add(lang);add(clear)
    }
    fun area(rows:Int)=JTextArea(rows,30).apply{
        lineWrap=true;wrapStyleWord=true;font=Font("SansSerif",Font.PLAIN,16)
        background=Color(28,29,46);foreground=ink;caretColor=violet;border=EmptyBorder(14,14,14,14)
    }
    val log=area(12).apply{isEditable=false}
    val input=area(3)
    val composer=JPanel(BorderLayout(10,0)).apply{
        background=bg;add(JScrollPane(input));add(send,BorderLayout.LINE_END)
    }
    root.add(head,BorderLayout.NORTH);root.add(JScrollPane(log));root.add(composer,BorderLayout.SOUTH)
    val turns=mutableListOf<Orion.Turn>()
    var busy=false
    fun update(){
        val tag=lang.text.trim()
        clear.text=labels.get(tag,0)
        send.text=if(busy)"…" else labels.get(tag,19)
        log.componentOrientation=ComponentOrientation.getOrientation(java.util.Locale.forLanguageTag(tag))
        input.componentOrientation=log.componentOrientation
        if(turns.isEmpty())log.text=labels.get(tag,17)
    }
    clear.addActionListener{turns.clear();input.text="";update();input.requestFocusInWindow()}
    lang.addActionListener{update()}
    lang.addFocusListener(object:FocusAdapter(){override fun focusLost(e:FocusEvent){update()}})
    fun submit(){
        val prompt=input.text.trim()
        val tag=lang.text.trim()
        if(busy||prompt.isEmpty())return
        if(!Regex("[a-zA-Z]{2,3}(-[a-zA-Z]{2,4})*").matches(tag)){lang.requestFocusInWindow();return}
        if(prompt.length>31000){JOptionPane.showMessageDialog(frame,"Max 31000");return}
        val selected=model.selectedItem.toString()
        prefs.put("language",tag)
        busy=true
        listOf(clear,send,model,lang,input).forEach{it.isEnabled=false}
        if(turns.isEmpty())log.text=""
        turns.add(Orion.Turn("user",prompt))
        log.append("›  $prompt\n\nOrion $selected\n");input.text="";update()
        val payload=turns.toList()
        thread(isDaemon=true){
            val result=runCatching{Orion.reply(selected,tag,payload)}
            EventQueue.invokeLater{
                result.onSuccess{turns.add(Orion.Turn("ai",it));log.append(it+"\n\n")}
                    .onFailure{turns.removeAt(turns.lastIndex);input.text=prompt;log.append("⚠ "+it.message+"\n")}
                busy=false
                listOf(clear,send,model,lang,input).forEach{it.isEnabled=true}
                update();input.requestFocusInWindow();log.caretPosition=log.document.length
            }
        }
    }
    send.addActionListener{submit()}
    input.inputMap.put(KeyStroke.getKeyStroke(KeyEvent.VK_ENTER,0),"send")
    input.actionMap.put("send",object:AbstractAction(){override fun actionPerformed(e:ActionEvent){submit()}})
    frame.minimumSize=Dimension(620,450);frame.setSize(930,720)
    frame.setLocationRelativeTo(null);frame.isVisible=true;update();input.requestFocusInWindow()
    if(lang.text.isBlank())thread(isDaemon=true){
        val detected=Orion.detect()
        EventQueue.invokeLater{if(lang.text.isBlank()){lang.text=detected;update()}}
    }
}
