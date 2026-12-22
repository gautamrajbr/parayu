using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Shapes;

// Drive: Jump Master's own cursor (`cursor {x, y, state, ms}`, physical pixels). It starts
// at the person's pointer and travels to each target in `ms`; the worker holds the step for
// the same time (pc/freefall_pc/activity.py), so it arrives before the click. One
// click-through window that is never activated and is left out of screen captures.
partial class Desktop {
    sealed class CursorMove {public double X, Y, Ms; public bool Press;}
    Window cursorMark;
    ScaleTransform cursorSize, ripple;
    Ellipse cursorRipple;
    readonly Queue<CursorMove> cursorMoves=new Queue<CursorMove>();
    readonly Stopwatch cursorClock=new Stopwatch();
    CursorMove cursorMove;   // the one under way
    Point cursorFrom;

    void Init_AgentCursor(){
        AddRequestFields(delegate(RunPlan plan,Dictionary<string,object> request){
            if(plan.Mode==3 && cfg.Marks && SystemParameters.ClientAreaAnimation)request["cursor_glide"]=true;
        });
    }
    void CursorMark(Dictionary<string,object> data){
        object x,y,state,ms;
        if(Demo || !cfg.Marks || !data.TryGetValue("x",out x) || !data.TryGetValue("y",out y))return;
        data.TryGetValue("state",out state);data.TryGetValue("ms",out ms);
        double px,py,time;
        try{px=Convert.ToDouble(x);py=Convert.ToDouble(y);time=ms==null?0:Convert.ToDouble(ms);}catch(Exception){return;}
        string verb=state as string;
        if(verb=="done" || verb=="idle"){HideCursorMark();return;}
        var monitors=MonitorsNow();
        var at=LiveRules.MarkerAt(monitors,px,py,Theme.CursorRoom);
        if(at==null){HideCursorMark();return;}
        if(cursorMark==null){
            CreateCursor();
            var mouse=System.Windows.Forms.Cursor.Position;
            var from=LiveRules.MarkerAt(monitors,mouse.X,mouse.Y,Theme.CursorRoom)??at;
            cursorMark.Left=from.X;cursorMark.Top=from.Y;
            cursorMark.Show();
        }
        cursorMoves.Enqueue(new CursorMove{X=at.X,Y=at.Y,Ms=time,Press=verb=="click" || verb=="double" || verb=="drag"});
        if(cursorMove==null)NextCursorMove();
    }
    void CreateCursor(){
        double middle=Theme.CursorRoom/2;
        ripple=new ScaleTransform(0,0);
        cursorRipple=new Ellipse{Width=Theme.CursorRoom,Height=Theme.CursorRoom,StrokeThickness=Theme.CursorEdge,Opacity=0,
            RenderTransformOrigin=new Point(.5,.5),RenderTransform=ripple};
        Ui.Paint(cursorRipple,Shape.StrokeProperty,Token.Signal);
        cursorSize=new ScaleTransform(1,1,middle,middle);
        // The white edge is drawn half outside the shape, so the tip stays on the target.
        var arrow=new Path{Data=Flower.Pointer(middle,middle,Theme.CursorSize),Fill=Theme.CursorInk,Stroke=Theme.CursorRim,
            StrokeThickness=Theme.CursorEdge,StrokeLineJoin=PenLineJoin.Round,RenderTransform=cursorSize};
        var room=new Grid{IsHitTestVisible=false,Width=Theme.CursorRoom,Height=Theme.CursorRoom};
        room.Children.Add(cursorRipple);room.Children.Add(arrow);
        var w=cursorMark=new Window{WindowStyle=WindowStyle.None,AllowsTransparency=true,Background=Brushes.Transparent,
            Width=Theme.CursorRoom,Height=Theme.CursorRoom,ShowInTaskbar=false,Topmost=true,ShowActivated=false,
            ResizeMode=ResizeMode.NoResize,Content=room,Title="Pointer"};
        w.SourceInitialized+=delegate{
            var hw=new WindowInteropHelper(w).Handle;SetWindowLong(hw,-20,GetWindowLong(hw,-20)|0x08000020);
            SetWindowDisplayAffinity(hw,0x11);
        };
    }
    void NextCursorMove(){
        while(cursorMoves.Count>0){
            cursorMove=cursorMoves.Dequeue();
            cursorFrom=new Point(cursorMark.Left,cursorMark.Top);
            if(cursorMove.Ms>0 && SystemParameters.ClientAreaAnimation){
                cursorClock.Restart();
                CompositionTarget.Rendering+=CursorFrame;
                return;
            }
            CursorArrived();
        }
        cursorMove=null;
    }
    void CursorFrame(object sender,EventArgs e){
        double t=cursorClock.Elapsed.TotalMilliseconds/cursorMove.Ms;
        if(t>=1){
            CompositionTarget.Rendering-=CursorFrame;
            CursorArrived();NextCursorMove();
            return;
        }
        var at=LiveRules.GlideAt(cursorFrom.X,cursorFrom.Y,cursorMove.X,cursorMove.Y,t,Theme.CursorBow);
        cursorMark.Left=at.X;cursorMark.Top=at.Y;
    }
    void CursorArrived(){
        cursorMark.Left=cursorMove.X;cursorMark.Top=cursorMove.Y;
        if(!cursorMove.Press || !SystemParameters.ClientAreaAnimation)return;
        var dip=new DoubleAnimation(Theme.CursorPressed,1,Theme.Slide);
        cursorSize.BeginAnimation(ScaleTransform.ScaleXProperty,dip);cursorSize.BeginAnimation(ScaleTransform.ScaleYProperty,dip);
        var grow=new DoubleAnimation(0,1,Theme.Slide);
        ripple.BeginAnimation(ScaleTransform.ScaleXProperty,grow);ripple.BeginAnimation(ScaleTransform.ScaleYProperty,grow);
        cursorRipple.BeginAnimation(UIElement.OpacityProperty,new DoubleAnimation(1,0,Theme.Slide));
    }
    void HideCursorMark(){
        CompositionTarget.Rendering-=CursorFrame;
        cursorMoves.Clear();cursorMove=null;
        var w=cursorMark;cursorMark=null;
        if(w!=null)w.Close();
    }
}
