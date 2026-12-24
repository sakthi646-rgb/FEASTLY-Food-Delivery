from decimal import Decimal
from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import (
    BooleanField,
    DecimalField,
    IntegerField,
    PasswordField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
    TimeField,
)
from wtforms.validators import (
    DataRequired,
    Email,
    EqualTo,
    Length,
    NumberRange,
    Optional,
    Regexp,
)


class RegisterForm(FlaskForm):
    full_name = StringField("Full Name", validators=[DataRequired(), Length(min=2, max=120)])
    username = StringField(
        "Username",
        validators=[
            DataRequired(),
            Length(min=3, max=40),
            Regexp(r"^[A-Za-z0-9_.-]+$", message="Username may only contain letters, numbers, underscores, dots, and hyphens."),
        ],
    )
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    phone = StringField(
        "Phone Number",
        validators=[
            DataRequired(),
            Regexp(r"^[0-9+\-\s]{10,15}$", message="Enter a valid phone number."),
        ],
    )
    role = SelectField(
        "Account Type",
        choices=[
            ("customer", "Customer"),
            ("restaurant_owner", "Restaurant Partner (Requires Admin Approval)"),
            ("delivery_partner", "Delivery Partner (Requires Admin Approval)"),
        ],
        default="customer",
    )
    password = PasswordField("Password", validators=[DataRequired(), Length(min=8, max=72)])
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )
    # Optional partner fields
    vehicle_type = SelectField(
        "Vehicle Type",
        choices=[("Motorcycle", "Motorcycle"), ("Scooter", "Scooter"), ("Bicycle", "Bicycle"), ("Car", "Car")],
        validators=[Optional()],
    )
    vehicle_number = StringField("Vehicle Registration No.", validators=[Optional(), Length(max=40)])
    license_number = StringField("Driving License No.", validators=[Optional(), Length(max=60)])
    submit = SubmitField("Create Account")


class LoginForm(FlaskForm):
    identifier = StringField("Email or Username", validators=[DataRequired(), Length(min=3, max=120)])
    password = PasswordField("Password", validators=[DataRequired()])
    remember_me = BooleanField("Remember Me")
    submit = SubmitField("Sign In")


class ForgotPasswordForm(FlaskForm):
    email = StringField("Email Address", validators=[DataRequired(), Email()])
    submit = SubmitField("Send Reset Link")


class ResetPasswordForm(FlaskForm):
    password = PasswordField("New Password", validators=[DataRequired(), Length(min=8, max=72)])
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )
    submit = SubmitField("Reset Password")


class ChangePasswordForm(FlaskForm):
    current_password = PasswordField("Current Password", validators=[DataRequired()])
    new_password = PasswordField("New Password", validators=[DataRequired(), Length(min=8, max=72)])
    confirm_password = PasswordField(
        "Confirm New Password",
        validators=[DataRequired(), EqualTo("new_password", message="Passwords must match.")],
    )
    submit = SubmitField("Update Password")


class ProfileForm(FlaskForm):
    full_name = StringField("Full Name", validators=[DataRequired(), Length(min=2, max=120)])
    phone = StringField(
        "Phone Number",
        validators=[DataRequired(), Regexp(r"^[0-9+\-\s]{10,15}$", message="Enter a valid phone number.")],
    )
    profile_image = FileField(
        "Profile Photo",
        validators=[Optional(), FileAllowed(["jpg", "jpeg", "png", "webp"], "Images only (JPG, PNG, WebP).")],
    )
    submit = SubmitField("Save Profile")


class AddressForm(FlaskForm):
    label = SelectField("Label", choices=[("Home", "Home"), ("Work", "Work"), ("Other", "Other")], default="Home")
    recipient_name = StringField("Recipient Name", validators=[DataRequired(), Length(min=2, max=120)])
    phone = StringField(
        "Phone",
        validators=[DataRequired(), Regexp(r"^[0-9+\-\s]{10,15}$", message="Enter a valid phone number.")],
    )
    address_line1 = StringField("Address Line 1", validators=[DataRequired(), Length(min=5, max=255)])
    address_line2 = StringField("Address Line 2", validators=[Optional(), Length(max=255)])
    landmark = StringField("Landmark", validators=[Optional(), Length(max=150)])
    city = StringField("City", validators=[DataRequired(), Length(min=2, max=80)])
    state = StringField("State", validators=[DataRequired(), Length(min=2, max=80)])
    postal_code = StringField(
        "PIN Code",
        validators=[DataRequired(), Regexp(r"^[0-9]{5,10}$", message="Enter a valid postal/PIN code.")],
    )
    is_default = BooleanField("Set as default delivery address")
    submit = SubmitField("Save Address")


class RestaurantProfileForm(FlaskForm):
    name = StringField("Restaurant Name", validators=[DataRequired(), Length(min=2, max=150)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=1000)])
    cuisine_type = StringField("Cuisine Type", validators=[DataRequired(), Length(min=2, max=150)])
    address = StringField("Address", validators=[DataRequired(), Length(min=5, max=255)])
    city = StringField("City", validators=[DataRequired(), Length(min=2, max=80)])
    state = StringField("State", validators=[DataRequired(), Length(min=2, max=80)])
    postal_code = StringField("PIN Code", validators=[DataRequired(), Length(min=4, max=20)])
    phone = StringField("Phone", validators=[DataRequired(), Length(min=8, max=20)])
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    opening_time = TimeField("Opening Time", validators=[DataRequired()])
    closing_time = TimeField("Closing Time", validators=[DataRequired()])
    delivery_fee = DecimalField("Delivery Fee (₹)", validators=[DataRequired(), NumberRange(min=0, max=500)], places=2)
    estimated_delivery_mins = IntegerField("Estimated Delivery (mins)", validators=[DataRequired(), NumberRange(min=10, max=180)])
    minimum_order_amount = DecimalField("Minimum Order (₹)", validators=[DataRequired(), NumberRange(min=0, max=5000)], places=2)
    average_cost_for_two = DecimalField("Cost for Two (₹)", validators=[DataRequired(), NumberRange(min=50, max=10000)], places=2)
    veg_classification = SelectField(
        "Classification",
        choices=[("both", "Veg & Non-Veg"), ("veg", "Pure Veg"), ("non_veg", "Non-Veg")],
    )
    is_accepting_orders = BooleanField("Currently Accepting Orders")
    logo_image = FileField("Restaurant Logo", validators=[Optional(), FileAllowed(["jpg", "jpeg", "png", "webp"])])
    cover_image = FileField("Cover Image", validators=[Optional(), FileAllowed(["jpg", "jpeg", "png", "webp"])])
    submit = SubmitField("Save Restaurant")


class MenuItemForm(FlaskForm):
    name = StringField("Dish Name", validators=[DataRequired(), Length(min=2, max=150)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=1000)])
    category_id = SelectField("Menu Category", coerce=int, validators=[Optional()])
    global_category_id = SelectField("Food Cuisine Category", coerce=int, validators=[Optional()])
    price = DecimalField("Price (₹)", validators=[DataRequired(), NumberRange(min=Decimal("1.00"), max=Decimal("50000.00"))], places=2)
    discount_price = DecimalField("Discount Price (₹)", validators=[Optional(), NumberRange(min=Decimal("1.00"), max=Decimal("50000.00"))], places=2)
    preparation_time_mins = IntegerField("Prep Time (mins)", validators=[DataRequired(), NumberRange(min=5, max=120)], default=20)
    is_veg = BooleanField("Vegetarian Dish", default=True)
    is_available = BooleanField("Available Now", default=True)
    is_bestseller = BooleanField("Mark as Bestseller", default=False)
    customization_text = StringField(
        "Customization Options (comma-separated, e.g. Mild, Medium, Spicy)",
        validators=[Optional(), Length(max=255)],
    )
    food_image = FileField("Dish Photograph", validators=[Optional(), FileAllowed(["jpg", "jpeg", "png", "webp"])])
    submit = SubmitField("Save Menu Item")


class CategoryForm(FlaskForm):
    name = StringField("Category Name", validators=[DataRequired(), Length(min=2, max=100)])
    description = StringField("Description", validators=[Optional(), Length(max=255)])
    display_order = IntegerField("Display Order", default=1, validators=[NumberRange(min=0, max=999)])
    submit = SubmitField("Save Category")


class CouponForm(FlaskForm):
    code = StringField("Coupon Code", validators=[DataRequired(), Length(min=3, max=40)])
    title = StringField("Offer Title", validators=[DataRequired(), Length(min=3, max=120)])
    description = StringField("Description", validators=[Optional(), Length(max=255)])
    discount_type = SelectField("Discount Type", choices=[("percentage", "Percentage (%)"), ("flat", "Flat Amount (₹)")])
    discount_value = DecimalField("Discount Value", validators=[DataRequired(), NumberRange(min=Decimal("1.00"))], places=2)
    max_discount_amount = DecimalField("Max Discount (₹)", validators=[Optional(), NumberRange(min=Decimal("1.00"))], places=2)
    min_order_amount = DecimalField("Min Order Amount (₹)", validators=[DataRequired(), NumberRange(min=Decimal("0.00"))], places=2, default=Decimal("199.00"))
    usage_limit = IntegerField("Total Usage Limit", validators=[Optional(), NumberRange(min=1)])
    per_user_limit = IntegerField("Per User Limit", validators=[DataRequired(), NumberRange(min=1, max=50)], default=3)
    valid_days = IntegerField("Valid For (Days)", validators=[DataRequired(), NumberRange(min=1, max=365)], default=30)
    is_active = BooleanField("Active", default=True)
    submit = SubmitField("Save Coupon")


class ReviewForm(FlaskForm):
    restaurant_rating = SelectField(
        "Restaurant Rating",
        coerce=int,
        choices=[(5, "5 - Exceptional"), (4, "4 - Great"), (3, "3 - Good"), (2, "2 - Fair"), (1, "1 - Poor")],
        validators=[DataRequired()],
    )
    delivery_rating = SelectField(
        "Delivery Rating",
        coerce=int,
        choices=[(0, "Not Applicable"), (5, "5 - Super Fast"), (4, "4 - Good"), (3, "3 - Okay"), (2, "2 - Slow"), (1, "1 - Poor")],
        validators=[Optional()],
    )
    comment = TextAreaField("Your Review", validators=[Optional(), Length(max=1000)])
    submit = SubmitField("Submit Review")
