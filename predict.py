import pandas as pd
import joblib

# Load the already-trained model
loaded_model = joblib.load("models/missed_dose_model.pkl")

print("ML model loaded successfully!")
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
    # Test prediction
    if prediction[0] == 1:
        return "Likely to miss the dose"
    else:
        return "Likely to take the dose"
