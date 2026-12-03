import pandas as pd

# Load dataset
data = pd.read_csv("dataset/medicine_history.csv")

# Input features
X = data[["missed_before", "snoozed_before",
          "dose_hour", "day_of_week"]]

# Target output
y = data["next_dose_missed"]

# Display input and output
print("Input Features:")
print(X)

print("\nTarget Output:")
print(y)
from sklearn.model_selection import train_test_split

# Split the dataset
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.3, random_state=42, stratify=y
)

print("\nTraining data:", X_train.shape)
print("Testing data:", X_test.shape)
from sklearn.linear_model import LogisticRegression

# Create the model
model = LogisticRegression()

# Train the model
model.fit(X_train, y_train)

print("\nModel training completed successfully!")
from sklearn.metrics import accuracy_score

# Make predictions on test data
y_pred = model.predict(X_test)

# Calculate accuracy
accuracy = accuracy_score(y_test, y_pred)

print("\nActual Values:", list(y_test))
print("Predicted Values:", list(y_pred))
print("Model Accuracy:", accuracy)
import joblib

# Save the trained model
joblib.dump(model, "models/missed_dose_model.pkl")

print("\nModel saved successfully!")
# Load the saved model
loaded_model = joblib.load("models/missed_dose_model.pkl")

print("\nSaved model loaded successfully!")
def predict_missed_dose(missed_before, snoozed_before,
                        dose_hour, day_of_week):

    input_data = pd.DataFrame([{
        "missed_before": missed_before,
        "snoozed_before": snoozed_before,
        "dose_hour": dose_hour,
        "day_of_week": day_of_week
    }])

    prediction = loaded_model.predict(input_data)

    if prediction[0] == 1:
        return "Likely to miss the dose"
    else:
        return "Likely to take the dose"
    # Test the prediction function
result = predict_missed_dose(3, 2, 21, 3)

print("\nPrediction Result:", result)