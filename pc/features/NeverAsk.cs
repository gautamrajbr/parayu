using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using System.Windows.Controls;

// "Never ask me": risky steps in Background and Drive run without the review of one
// action (Session.cs). Off until the person turns it on, here or with the button in the
// review itself. It reaches the worker as request field "never_ask"
// (pc/freefall_pc/features/review.py), which then answers the brain's question itself.
// What the safety gate refuses stays refused, and a task from an MCP client still asks.
partial class Desktop {
    public partial class Profile { public bool NeverAsk; }

    CheckBox neverAskBox;

    void Init_NeverAsk(){
        AddSettingsSection("Questions before risky steps",150,delegate{
            neverAskBox=Ui.Toggle("Never ask me");
            return Ui.Rows(neverAskBox,Ui.Note(
                "Sends, deletes, payments, passwords and closing without saving then run at once, in every app you share. "+
                "A web page or a message could mislead the model into one. Stop and Esc twice still work."));
        },delegate(Profile p){neverAskBox.IsChecked=p.NeverAsk;},
        delegate(Profile p){p.NeverAsk=neverAskBox.IsChecked==true;},null);
        AddRequestFields(delegate(RunPlan plan,Dictionary<string,object> request){
            if(cfg.NeverAsk && mcpTaskId==0 && plan.Mode>=2)request["never_ask"]=true;
        });
    }
    // The button in the review: this step and every later one, also in the session that runs now.
    void NeverAskAgain(){
        cfg.NeverAsk=true;
        SaveProfile();
        Decide(true,true);
    }

    async Task Check_NeverAsk(){
        bool saved=cfg.NeverAsk;
        try{
            Func<int,bool> sent=delegate(int mode){
                var fields=new Dictionary<string,object>();
                foreach(var fill in requestHooks)fill(new RunPlan{App="fixtureapp",Identity="10-20",Vendor=1,Mode=mode},fields);
                return fields.ContainsKey("never_ask");
            };
            if(new Profile().NeverAsk)throw new Exception("A new install does not ask");
            cfg.NeverAsk=false;
            if(sent(2) || sent(3))throw new Exception("Never ask was sent while it is off");
            cfg.NeverAsk=true;
            if(!sent(2) || !sent(3) || sent(1))throw new Exception("Never ask must go out in Background and Drive only");
            mcpTaskId=7;
            try{if(sent(3))throw new Exception("A task from an MCP client must still ask");}finally{mcpTaskId=0;}
        }finally{cfg.NeverAsk=saved;}
        await Task.Yield();
    }
}
