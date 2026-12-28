import tkinter as tk, orion_assist
r=tk.Tk()
r.title('Prova Orion AI')
r.overrideredirect(True)
r.geometry('1600x940+0+0')
count=0
def other():
 global count
 count+=1
 r.title('Click '+str(count))
 print('Click',count,flush=True)
for i,name in enumerate(('Desktop','FileHub Pro','Orion Shell','Orion DocSuite')):
 tk.Button(r,text=name,command=lambda n=name:orion_assist.show(n,toggle=True)).place(x=40,y=40+100*i,width=200,height=70)
tk.Button(r,text='App',command=other).place(x=40,y=440,width=200,height=70)
r.mainloop()
