using System;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Shapes;

// The companion's sign: a blue flower with a pointer in it (DESIGN.md section 6).
// Core, the round centre under the petals, takes the signal colour while something is
// live. The petals grow a little with the microphone level.
sealed class Flower : Grid {
    public readonly Ellipse Core;
    readonly ScaleTransform size=new ScaleTransform(1,1);
    public Flower(double width){
        Width=Height=width;
        VerticalAlignment=VerticalAlignment.Center;HorizontalAlignment=HorizontalAlignment.Center;
        var petals=new Grid{RenderTransformOrigin=new Point(.5,.5),RenderTransform=size,IsHitTestVisible=false};
        Core=new Ellipse{Width=width*.6,Height=width*.6,HorizontalAlignment=HorizontalAlignment.Center,VerticalAlignment=VerticalAlignment.Center};
        petals.Children.Add(Core);
        petals.Children.Add(new Path{Data=Outline(width),Fill=Theme.FlowerFill,Stroke=Theme.FlowerEdge,StrokeThickness=width*Theme.FlowerRim});
        Children.Add(petals);
        Children.Add(new Path{Data=Pointer(width*.36,width*.37,width*.28),Fill=Theme.FlowerMark,Stroke=Theme.FlowerMark,
            StrokeThickness=width*Theme.FlowerRim*3,StrokeLineJoin=PenLineJoin.Round,IsHitTestVisible=false});
    }
    // Seven round petals around a middle, as one outline.
    static Geometry Outline(double width){
        var all=new GeometryGroup{FillRule=FillRule.Nonzero};
        double c=width/2, petal=width*.165, ring=width*.31;
        all.Children.Add(new EllipseGeometry(new Point(c,c),ring,ring));
        for(int i=0;i<7;i++){
            double a=Math.PI*2*i/7-Math.PI/2;
            all.Children.Add(new EllipseGeometry(new Point(c+ring*Math.Cos(a),c+ring*Math.Sin(a)),petal,petal));
        }
        var outline=all.GetOutlinedPathGeometry();outline.Freeze();
        return outline;
    }
    // An arrowhead whose tip is its top-left corner, at (x, y). Also the cursor (AgentCursor.cs).
    public static Geometry Pointer(double x,double y,double side){
        var figure=new PathFigure{StartPoint=new Point(x,y),IsClosed=true};
        figure.Segments.Add(new LineSegment(new Point(x+side*1.1,y+side*.38),true));
        figure.Segments.Add(new LineSegment(new Point(x+side*.56,y+side*.58),true));
        figure.Segments.Add(new LineSegment(new Point(x+side*.36,y+side*1.1),true));
        var shape=new PathGeometry(new[]{figure});shape.Freeze();
        return shape;
    }
    // The microphone level, 0 to 1. Nothing moves with Windows animations off.
    public void Level(double level){
        if(!SystemParameters.ClientAreaAnimation)return;
        var to=new DoubleAnimation(1+Theme.FlowerGrow*Math.Max(0,Math.Min(1,level)),Theme.Motion);
        size.BeginAnimation(ScaleTransform.ScaleXProperty,to);size.BeginAnimation(ScaleTransform.ScaleYProperty,to);
    }
}
