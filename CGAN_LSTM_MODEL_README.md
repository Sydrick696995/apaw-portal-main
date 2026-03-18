# CGAN + LSTM Hybrid Model - Weather Prediction System

## Overview

The weather prediction system has been upgraded from a **GAN scaffolding baseline** to a **Conditional GAN (CGAN) + LSTM hybrid deep learning model**. This advanced architecture combines the strengths of both:

- **LSTM Networks**: Temporal sequence learning and pattern recognition
- **Conditional GANs**: Realistic weather pattern generation conditioned on current state

## Architecture Components

### 1. LSTM Encoder
- **Purpose**: Processes historical weather sequences to extract temporal patterns
- **Layers**: 2 bidirectional LSTM layers (64 → 32 units) with dropout (0.2)
- **Input**: 24 hours of historical data (Temperature, Humidity, Rainfall)
- **Output**: Temporal feature vector (16 dimensions)

### 2. Condition Encoder
- **Purpose**: Encodes current weather state and temporal context
- **Input**: 6-dimensional condition vector
  - Normalized temperature, humidity, rainfall (current state)
  - Hour of day, day of week, month (temporal features)
- **Output**: Condition embedding (16 dimensions)

### 3. Conditional Generator
- **Purpose**: Generates realistic future weather sequences conditioned on input
- **Architecture**:
  - Takes noise (latent_dim=64) + condition embedding as input
  - Dense layers for information expansion (128 → 256 units)
  - LSTM layers for temporal generation (64 → 32 units)
  - Output layer with sigmoid activation for normalized predictions
- **Output**: 24-hour forecast sequences with 3 features (Temp, Humidity, Rainfall)

### 4. Discriminator
- **Purpose**: Classifies real vs. generated weather sequences
- **Architecture**:
  - LSTM layers for sequence processing (64 → 32 units)
  - Condition fusion for conditional discrimination
  - Dense layers for classification (64 → 32 → 1)
- **Loss**: Binary crossentropy with Adam optimizer (lr=0.0002)

## Key Advantages

### Over GAN Scaffolding
1. **Learned Temporal Patterns**: LSTM extracts actual temporal dependencies instead of fixed scaling rules
2. **Probabilistic Predictions**: Ensemble-based predictions with uncertainty quantification
3. **Conditional Generation**: Forecasts are conditioned on current weather state, not just stateful scaling
4. **Realistic Patterns**: GANs learn realistic weather correlations (e.g., humidity-rainfall relationship)

### Model Capabilities
- **Multi-timestep Predictions**: Generates sequences of 24 hours ahead
- **Ensemble Forecasting**: Multiple samples (default: 5) for robust predictions
- **Uncertainty Quantification**: Statistical measures (standard deviation) of ensemble predictions
- **Graceful Degradation**: Falls back to statistical baseline if TensorFlow unavailable

## Data Normalization

All inputs/outputs are normalized to [0, 1] range:

```
Temperature:     [15°C - 45°C]  → [0, 1]
Humidity:        [20% - 100%]   → [0, 1]
Rainfall:        [0mm - 50mm]   → [0, 1]
Hour of Day:     [0 - 23]       → [0, 1]
Day of Week:     [0 - 6]        → [0, 1]
Month:           [1 - 12]       → [0, 1]
```

## Prediction Flow

```
1. Historical Readings (24h)
   ↓
2. LSTM Encoder → Temporal Features (16D)
   ↓
3. Current Weather State + Temporal Features
   ↓
4. Condition Encoder → Condition Embedding (16D)
   ↓
5. Generator (Noise + Condition) → Generated Forecasts (24h × 3 features)
   ↓
6. Ensemble Aggregation (mean/stdev across samples)
   ↓
7. Denormalization → Final Predictions with Uncertainty
```

## Usage Example

```python
from services.weather_prediction_service import WeatherPredictionService

# Initialize service
prediction_service = WeatherPredictionService()

# Get predictions
weather_data = [...]  # List of historical readings
sites = [...]        # List of monitoring sites

overview = prediction_service.get_prediction_overview(weather_data, sites)

# Result structure:
# {
#   "model": {
#     "name": "Conditional GAN + LSTM Weather Predictor",
#     "version": "cgan-lstm-v1",
#     "ready": true,
#     "status": "Advanced Hybrid Model (CGAN + LSTM)",
#     "message": "Probabilistic weather forecasts..."
#   },
#   "stations": [
#     {
#       "id": "station_1",
#       "name": "Station Name",
#       "predictions": {
#         "hourly": {
#           "title": "Hourly Forecast",
#           "horizon": "Next 6 Hours",
#           "temperature": 27.5,
#           "humidity": 65.2,
#           "rainfall": 1.3,
#           "confidence": 72,
#           "uncertainty": {
#             "temperature_uncertainty": 1.2,
#             "humidity_uncertainty": 3.1,
#             "rainfall_uncertainty": 0.8
#           },
#           "outlook": "Stable local weather pattern expected"
#         },
#         "daily": {...},
#         "weekly": {...}
#       }
#     }
#   ]
# }
```

## Training Strategy

### Phase 1: Pre-training
```python
from services.weather_model_utils import ModelTrainer, WeatherDataGenerator

# Prepare training data
generator = WeatherDataGenerator(lookback_steps=24, forecast_steps=24)
X_train, y_train = generator.create_sequences(temps, humidities, rainfalls)

# Train
trainer = ModelTrainer(weather_model)
history = trainer.train(
    X_train, 
    condition_vectors,
    epochs=50,
    batch_size=32,
    validation_split=0.2
)
```

### Phase 2: Fine-tuning
- Continue training with recent weather data
- Use learning rate scheduling (decay)
- Monitor validation loss for early stopping

## Model Performance Metrics

```python
from services.weather_model_utils import ModelEvaluator

# Evaluate predictions
metrics = ModelEvaluator.evaluate_predictions(
    y_true=actual_temps,
    y_pred=predicted_temps,
    prediction_type="temperature"
)

# Results: MAE, RMSE, MAPE, Directional Accuracy
```

## Files Modified/Created

1. **services/weather_cgan_lstm_model.py**
   - Core CGAN+LSTM model implementation
   - Data normalization
   - Prediction inference

2. **services/weather_model_utils.py**
   - Training utilities
   - Data generation
   - Model evaluation
   - Checkpoint management

3. **services/weather_prediction_service.py**
   - Integrated hybrid model
   - Updated prediction methods
   - Ensemble aggregation

4. **requirements.txt**
   - Added: `tensorflow==2.15.0`
   - Added: `numpy==1.24.3`
   - Added: `scikit-learn==1.5.1`

## Fallback Mechanism

If TensorFlow is not available or model is not trained:
- System automatically uses statistical baseline predictions
- Historical mean values with learned seasonal adjustments
- No runtime errors - graceful degradation

## Configuration Parameters

| Parameter | Default | Purpose |
|-----------|---------|---------|
| `lookback_steps` | 24 | Hours of historical data to use |
| `forecast_steps` | 24 | Hours ahead to predict |
| `latent_dim` | 64 | GAN latent space dimension |
| `num_samples` | 5 | Ensemble size for predictions |
| `dropout` | 0.2 | Regularization rate |
| `learning_rate` | 0.0002 | Adam optimizer learning rate |

## Next Steps for Production

1. **Data Collection**: Gather 1-2 years of historical weather data
2. **Model Training**: 
   ```bash
   python -c "from services.weather_model_utils import ModelTrainer; ..."
   ```
3. **Evaluation**: Compare predictions against held-out test set
4. **Fine-tuning**: Adjust hyperparameters based on performance
5. **Deployment**: Use `ModelCheckpoint` to save trained weights
6. **Monitoring**: Track prediction accuracy metrics in production

## Troubleshooting

### TensorFlow Not Found
```bash
pip install -r requirements.txt
```

### Out of Memory
- Reduce `batch_size` in training
- Reduce `forecast_steps` or `sequence_length`
- Use mixed precision: `tf.keras.mixed_precision.Policy('mixed_float16')`

### Poor Predictions
- Ensure data normalization is correct
- Verify condition vectors include all features
- Increase training epochs
- Check for data quality issues

## References

- [CGAN Paper](https://arxiv.org/abs/1411.1784): Mirza & Osindski (2014)
- [LSTM Overview](http://colah.github.io/posts/2015-08-Understanding-LSTMs/)
- [TensorFlow Documentation](https://www.tensorflow.org/api_docs)
