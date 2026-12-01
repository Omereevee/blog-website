import datetime
import hashlib

import flask
from flask import redirect, url_for
from flask_login import UserMixin, login_user, LoginManager, login_required, current_user, logout_user, login_manager
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import FlaskForm
from sqlalchemy.orm import Mapped, mapped_column, relationship
from werkzeug.security import check_password_hash, generate_password_hash
from forms import CreatePostForm as BlogForm
from forms import LoginForm, RegisterForm, CommentForm
from sqlalchemy import Integer, String, ForeignKey
import requests
from flask import Flask, render_template,request
import smtplib
from wtforms import StringField, SubmitField
from wtforms.validators import DataRequired
from flask_bootstrap import Bootstrap5
from flask_ckeditor import CKEditor, CKEditorField
from sqlalchemy import Text
from functools import wraps
import os
from flask import abort

mail = os.environ.get('mail')
password = os.environ.get('password')
#
# from dotenv import load_dotenv
# load_dotenv()

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get('SQLALCHEMY_DATABASE_URI')


app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY')
login_manager = LoginManager()
login_manager.init_app(app)
bootstrap = Bootstrap5(app)
db = SQLAlchemy(app)
ckeditor = CKEditor(app)


class Blog(db.Model):
    id:Mapped[int] = mapped_column(Integer, primary_key=True)
    title:Mapped[str] = mapped_column(String(250),unique=True, nullable=False)
    subtitle:Mapped[str] = mapped_column(String(250),nullable=False)
    img_url:Mapped[str] = mapped_column(String(250),nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    date:Mapped[str] = mapped_column(String(250),nullable=False)

    user = relationship("User", back_populates="blogs")
    user_id: Mapped[int] = mapped_column(ForeignKey('user.id'))
    comments: Mapped[list["Comments"]] = relationship(back_populates="blog")

    def __repr__(self):
        return f'blog: {self.title}'

# user DB

class User(UserMixin ,db.Model):
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(100), unique=True)
    password: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(1000))
    blogs: Mapped[list["Blog"]] = relationship(back_populates="user")
    comments: Mapped[list["Comments"]] = relationship(back_populates="user")

    def gravatar_url(self, size: int = 48, default: str = "identicon") -> str:
        clean_email = self.email.strip().lower().encode("utf-8")
        email_hash = hashlib.sha256(clean_email).hexdigest()
        return f"https://www.gravatar.com/avatar/{email_hash}?s={size}&d={default}"


# Comment DB


class Comments(UserMixin ,db.Model):
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    comment: Mapped[str] = mapped_column(String(100))
    user:Mapped["User"] = relationship("User", back_populates="comments")
    user_id: Mapped[int] = mapped_column(ForeignKey('user.id'))
    blog_id: Mapped[int] = mapped_column(ForeignKey('blog.id'))
    blog: Mapped["Blog"] = relationship("Blog", back_populates="comments")

with app.app_context():
    db.create_all()

def admin(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if current_user.is_authenticated and current_user.id == 1:
            return func(*args, **kwargs)
        abort(403)
    return wrapper


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

@app.route('/')
def home():
    all_posts = Blog.query.all()
    return render_template('index.html', posts=all_posts, logged_in=current_user.is_authenticated )

@app.route('/about')
def about():
    return render_template('about.html')

@app.route('/new-post', methods=["GET","POST"])
@login_required
@admin
def create_new_post():
    form = BlogForm()
    if request.method == 'POST':
        title = form.title.data.title()
        subtitle = form.subtitle.data.title()
        img_url = form.img_url.data
        body = form.body.data
        user = current_user
        date = datetime.datetime.now().strftime("%B %d %Y")

        new_blog = Blog(title=title,subtitle=subtitle,user=user,img_url=img_url,body=body,date=date,user_id=current_user.id)
        db.session.add(new_blog)
        db.session.commit()
        return redirect(url_for('home'))

    return render_template('new-post.html',title="Create New", form=form, logged_in=current_user.is_authenticated)


@app.route("/edit-post/<int:id>", methods=["GET", "POST"],strict_slashes=False)
@login_required
@admin
def edit_post(id):
    post = db.get_or_404(Blog, id)

    edit_form = BlogForm(
        title=post.title,
        subtitle=post.subtitle,
        user=post.user,
        img_url=post.img_url,
        body=post.body
    )

    if edit_form.validate_on_submit():
        post.title = edit_form.title.data
        post.subtitle = edit_form.subtitle.data
        post.user = current_user
        post.img_url = edit_form.img_url.data
        post.body = edit_form.body.data

        db.session.commit()
        return redirect(url_for('post',id=id))
    return render_template("new-post.html",title="Edit", form=edit_form, is_edit=True, logged_in=current_user.is_authenticated)

@app.route('/deleted/<int:id>',methods=["GET","POST"])
@login_required
@admin
def delete(id):
    with app.app_context():
        blog_to_delete = db.get_or_404(Blog, id)
        db.session.delete(blog_to_delete)
        db.session.commit()
    return render_template("index.html", logged_in=current_user.is_authenticated,)


@app.route('/contact',methods=["GET","POST"])
def contact():
    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        phone = request.form["phone"]
        message = request.form["message"]


        with smtplib.SMTP("smtp.gmail.com", port=587) as connection:
            connection.starttls()
            connection.login(user=mail, password=password)
            connection.sendmail(
                from_addr=email,
                to_addrs="omerkumble@gmail.com",
                msg=f"{message}"
            )

        return render_template('contact.html', Title="Sent Successfully", maincontent= False, logged_in=current_user.is_authenticated)

    else:
        return render_template('contact.html', Title="Contact me", maincontent=True, logged_in=current_user.is_authenticated)

@app.route('/post/<int:id>', methods=["GET","POST"])
def post(id):
    comment_form = CommentForm()
    blog = db.get_or_404(Blog, id)

    if request.method == 'POST' and current_user.is_authenticated:
        comment = comment_form.body.data
        new_comment = Comments(comment = comment, user_id=current_user.id, blog_id=blog.id)
        db.session.add(new_comment)
        db.session.commit()

        return redirect(url_for("post", id=id))
    elif request.method == 'POST' and not current_user.is_authenticated:
        flask.flash("log in to join the conversation.")


    return render_template('post.html', blog=blog, logged_in=current_user.is_authenticated, form=comment_form)


@app.route('/register', methods=["GET","POST"])
def register():
    all_posts = Blog.query.all()
    form = RegisterForm()
    if request.method == 'POST':
        name = request.form.get("username")
        email = request.form.get("email")
        org_password = request.form.get("password")

        user = db.session.execute(
            db.select(User).filter_by(email=email)
        ).scalar_one_or_none()

        if user:
            flask.flash("You've already signed up with that email, log in instead!")
            return redirect(url_for('login'))
        else:
            hashed_and_salted_password = generate_password_hash(org_password, method='pbkdf2:sha256', salt_length=8)
            new_user = User(name=name, email=email, password=hashed_and_salted_password)
            db.session.add(new_user)
            db.session.commit()

            login_user(new_user)

            return redirect(url_for('home', posts=all_posts))

    return render_template("register.html", logged_in=current_user.is_authenticated, form=form)


@app.route('/login',methods=["GET","POST"])
def login():
    form = LoginForm()
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')

        user = db.session.execute(
            db.select(User).filter_by(email=email)
        ).scalar_one_or_none()


        if not user:
            flask.flash('That email does not exist, please try again!')

        elif not check_password_hash(user.password, password):
            flask.flash('The password does not match!')

        elif user and check_password_hash(user.password, password):
            login_user(user)
            return redirect(url_for('home'))

    return render_template("login.html", form=form, logged_in=current_user.is_authenticated)


@app.route('/logout')
def logout():
    logout_user()
    return redirect(url_for('home'))

if __name__ == "__main__":
    app.run(debug=False)

