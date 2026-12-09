# Turtle graphics: a colourful spiral. Tap the drawing to finish.
import turtle

screen = turtle.Screen()
screen.bgcolor("black")
t = turtle.Turtle()
t.speed(0)
t.width(2)
colors = ["red", "orange", "yellow", "green", "cyan", "blue", "magenta"]
for i in range(180):
    t.pencolor(colors[i % len(colors)])
    t.forward(i * 1.5)
    t.left(59)
t.hideturtle()
screen.exitonclick()
