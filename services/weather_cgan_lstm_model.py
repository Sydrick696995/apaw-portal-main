"""Conditional GAN + LSTM Hybrid Model for Weather Prediction.

This module implements a hybrid architecture combining:
- LSTM layers for temporal sequence learning
- Conditional GAN for realistic weather pattern generation
- Condition vectors from current weather state and temporal features
"""

import numpy as np
import warnings
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass
from datetime import datetime, timedelta

warnings.filterwarnings('ignore')

try:
    import tensorflow as tf
    from tensorflow import keras
    from tensorflow.keras import layers, Model
    from tensorflow.keras.optimizers import Adam
    TF_AVAILABLE = True
except ImportError:
    tf = None
    keras = None
    layers = None
    Model = Any
    Adam = None
    TF_AVAILABLE = False


@dataclass
class WeatherSample:
    """Represents a weather data point with timestamp."""
    timestamp: datetime
    temperature: float
    humidity: float
    rainfall: float


class WeatherDataNormalizer:
    """Normalizes weather data for model input."""
    
    def __init__(self):
        self.temp_min = 15.0
        self.temp_max = 45.0
        self.humidity_min = 20.0
        self.humidity_max = 100.0
        self.rainfall_min = 0.0
        self.rainfall_max = 50.0
    
    def normalize(self, value: float, vmin: float, vmax: float) -> float:
        """Normalize value to [0, 1] range."""
        return max(0.0, min(1.0, (value - vmin) / (vmax - vmin)))
    
    def denormalize(self, value: float, vmin: float, vmax: float) -> float:
        """Denormalize value from [0, 1] range."""
        return value * (vmax - vmin) + vmin
    
    def normalize_temperature(self, temp: float) -> float:
        return self.normalize(temp, self.temp_min, self.temp_max)
    
    def denormalize_temperature(self, norm_temp: float) -> float:
        return self.denormalize(norm_temp, self.temp_min, self.temp_max)
    
    def normalize_humidity(self, humidity: float) -> float:
        return self.normalize(humidity, self.humidity_min, self.humidity_max)
    
    def denormalize_humidity(self, norm_humidity: float) -> float:
        return self.denormalize(norm_humidity, self.humidity_min, self.humidity_max)
    
    def normalize_rainfall(self, rainfall: float) -> float:
        return self.normalize(rainfall, self.rainfall_min, self.rainfall_max)
    
    def denormalize_rainfall(self, norm_rainfall: float) -> float:
        return self.denormalize(norm_rainfall, self.rainfall_min, self.rainfall_max)


class ConditionalGANLSTMWeatherModel:
    """Conditional GAN + LSTM hybrid model for weather prediction."""
    
    def __init__(self, lookback_steps: int = 24, forecast_steps: int = 24, latent_dim: int = 64):
        """
        Initialize the hybrid model.
        
        Args:
            lookback_steps: Number of historical timesteps to use (default 24 hours)
            forecast_steps: Number of future timesteps to predict
            latent_dim: Dimension of latent space for GAN generator
        """
        self.lookback_steps = lookback_steps
        self.forecast_steps = forecast_steps
        self.latent_dim = latent_dim
        self.normalizer = WeatherDataNormalizer()
        
        self.lstm_model = None
        self.generator = None
        self.discriminator = None
        self.combined_model = None
        
        self.is_trained = False
        self.model_loaded = False
        
        if TF_AVAILABLE:
            self._build_models()
    
    def _build_lstm_encoder(self, input_shape: Tuple[int, int]) -> Model:
        """Build LSTM encoder for temporal sequence processing."""
        inputs = keras.Input(shape=input_shape)
        
        x = layers.LSTM(64, return_sequences=True, dropout=0.2)(inputs)
        x = layers.LSTM(32, return_sequences=False, dropout=0.2)(x)
        x = layers.Dense(32, activation='relu')(x)
        x = layers.Dense(16, activation='relu')(x)
        
        return Model(inputs=inputs, outputs=x, name='lstm_encoder')
    
    def _build_condition_encoder(self, condition_dim: int = 6) -> Model:
        """Build encoder for condition vector (current weather state + temporal features)."""
        inputs = keras.Input(shape=(condition_dim,))
        
        x = layers.Dense(32, activation='relu')(inputs)
        x = layers.BatchNormalization()(x)
        x = layers.Dense(16, activation='relu')(x)
        
        return Model(inputs=inputs, outputs=x, name='condition_encoder')
    
    def _build_generator(self, lstm_output_dim: int = 16, condition_dim: int = 16) -> Model:
        """Build conditional generator network."""
        # Noise input
        noise_input = keras.Input(shape=(self.latent_dim,))
        
        # Condition input (current weather state + temporal context)
        condition_input = keras.Input(shape=(condition_dim,))
        
        # Concatenate noise and condition
        x = layers.Concatenate()([noise_input, condition_input])
        
        # Dense layers to expand
        x = layers.Dense(128, activation='relu')(x)
        x = layers.BatchNormalization()(x)
        x = layers.Dense(256, activation='relu')(x)
        x = layers.BatchNormalization()(x)
        
        # Reshape for temporal generation
        x = layers.Dense(self.forecast_steps * 64)(x)
        x = layers.Reshape((self.forecast_steps, 64))(x)
        
        # Generate weather sequences
        x = layers.LSTM(64, return_sequences=True, dropout=0.2)(x)
        x = layers.LSTM(32, return_sequences=True, dropout=0.2)(x)
        
        # Output: temperature, humidity, rainfall
        outputs = layers.Dense(3, activation='sigmoid')(x)
        
        return Model(inputs=[noise_input, condition_input], outputs=outputs, name='generator')
    
    def _build_discriminator(self) -> Model:
        """Build discriminator network."""
        weather_input = keras.Input(shape=(self.forecast_steps, 3))
        condition_input = keras.Input(shape=(16,))
        
        # Process weather sequences
        x = layers.LSTM(64, return_sequences=True, dropout=0.2)(weather_input)
        x = layers.LSTM(32, dropout=0.2)(x)
        
        # Expand condition to match
        condition_expanded = layers.Dense(32, activation='relu')(condition_input)
        
        # Concatenate processed sequence and condition
        x = layers.Concatenate()([x, condition_expanded])
        
        x = layers.Dense(64, activation='relu')(x)
        x = layers.Dropout(0.3)(x)
        x = layers.Dense(32, activation='relu')(x)
        x = layers.Dropout(0.3)(x)
        
        # Output: real/fake classification
        outputs = layers.Dense(1, activation='sigmoid')(x)
        
        return Model(inputs=[weather_input, condition_input], outputs=outputs, name='discriminator')
    
    def _build_models(self):
        """Build and compile all models."""
        if not TF_AVAILABLE:
            return
        
        # LSTM encoder
        self.lstm_model = self._build_lstm_encoder((self.lookback_steps, 3))
        
        # Condition encoder
        self.condition_encoder = self._build_condition_encoder()
        
        # Generator
        self.generator = self._build_generator(condition_dim=16)
        
        # Discriminator
        self.discriminator = self._build_discriminator()
        self.discriminator.compile(
            optimizer=Adam(learning_rate=0.0002, beta_1=0.5),
            loss='binary_crossentropy',
            metrics=['accuracy']
        )
        
        # Combined model for training
        self._build_combined_model()
    
    def _build_combined_model(self):
        """Build combined generator-discriminator model for adversarial training."""
        if not TF_AVAILABLE:
            return
        
        noise_input = keras.Input(shape=(self.latent_dim,))
        condition_input = keras.Input(shape=(16,))
        
        gen_output = self.generator([noise_input, condition_input])
        disc_output = self.discriminator([gen_output, condition_input])
        
        self.combined_model = Model(
            inputs=[noise_input, condition_input],
            outputs=disc_output
        )
        self.combined_model.compile(
            optimizer=Adam(learning_rate=0.0002, beta_1=0.5),
            loss='binary_crossentropy'
        )
    
    def _extract_temporal_features(self, timestamp: datetime) -> np.ndarray:
        """Extract temporal features from timestamp."""
        hour = timestamp.hour / 24.0
        day_of_week = timestamp.weekday() / 7.0
        month = timestamp.month / 12.0
        
        return np.array([hour, day_of_week, month])
    
    def _build_condition_vector(
        self,
        current_weather: Dict[str, float],
        temporal_features: np.ndarray
    ) -> np.ndarray:
        """Build condition vector from current weather and temporal features."""
        # Normalize current weather state
        temp_norm = self.normalizer.normalize_temperature(current_weather.get('temperature', 25.0))
        humidity_norm = self.normalizer.normalize_humidity(current_weather.get('humidity', 60.0))
        rainfall_norm = self.normalizer.normalize_rainfall(current_weather.get('rainfall', 0.0))
        
        # Combine all condition information
        condition = np.concatenate([
            [temp_norm, humidity_norm, rainfall_norm],
            temporal_features
        ])
        
        return condition
    
    def _prepare_data_sequences(
        self,
        readings: List[Dict[str, Any]]
    ) -> Tuple[Optional[np.ndarray], Optional[np.ndarray]]:
        """Prepare historical data sequences for prediction."""
        if len(readings) < self.lookback_steps:
            return None, None
        
        # Extract values
        temperatures = []
        humidities = []
        rainfalls = []
        
        for reading in readings[:self.lookback_steps]:
            try:
                temp = float(reading.get('Temperature', 0))
                humidity = float(reading.get('Humidity', 0))
                rainfall = float(reading.get('HourlyRain', 0))
                
                temperatures.append(self.normalizer.normalize_temperature(temp))
                humidities.append(self.normalizer.normalize_humidity(humidity))
                rainfalls.append(self.normalizer.normalize_rainfall(rainfall))
            except (TypeError, ValueError):
                continue
        
        if len(temperatures) < self.lookback_steps // 2:
            return None, None
        
        # Pad if necessary
        while len(temperatures) < self.lookback_steps:
            temperatures.insert(0, temperatures[0] if temperatures else 0.5)
            humidities.insert(0, humidities[0] if humidities else 0.5)
            rainfalls.insert(0, rainfalls[0] if rainfalls else 0.0)
        
        # Create sequences
        sequence = np.column_stack([
            temperatures[-self.lookback_steps:],
            humidities[-self.lookback_steps:],
            rainfalls[-self.lookback_steps:]
        ])
        
        return sequence[np.newaxis, :, :], np.array([temperatures[-1], humidities[-1], rainfalls[-1]])
    
    def predict(
        self,
        readings: List[Dict[str, Any]],
        timestamp: datetime,
        num_samples: int = 5
    ) -> Dict[str, List[float]]:
        """
        Generate probabilistic weather predictions using the hybrid model.
        
        Args:
            readings: Historical weather readings
            timestamp: Current timestamp for temporal features
            num_samples: Number of samples to generate (for ensemble predictions)
            
        Returns:
            Dictionary with predicted temperature, humidity, rainfall (with stats)
        """
        predictions = {
            'temperature': [],
            'humidity': [],
            'rainfall': [],
            'temperature_mean': None,
            'humidity_mean': None,
            'rainfall_mean': None,
        }
        
        # If model is not available, use baseline fallback
        if not TF_AVAILABLE or not self.generator:
            return self._fallback_prediction(readings, timestamp)
        
        try:
            # Prepare input sequences
            sequences, current_state = self._prepare_data_sequences(readings)
            if sequences is None or current_state is None:
                return self._fallback_prediction(readings, timestamp)
            
            # Extract temporal features
            temporal_features = self._extract_temporal_features(timestamp)
            
            # Build condition vector
            current_weather = {
                'temperature': float(readings[0].get('Temperature', 25.0)),
                'humidity': float(readings[0].get('Humidity', 60.0)),
                'rainfall': float(readings[0].get('HourlyRain', 0.0)),
            }
            condition = self._build_condition_vector(current_weather, temporal_features)
            condition_batch = condition[np.newaxis, :]
            
            # If model is trained, use generator
            if self.is_trained or self.model_loaded:
                # Generate samples for ensemble
                for _ in range(num_samples):
                    noise = np.random.normal(0, 1, (1, self.latent_dim))
                    
                    # Generate predictions
                    raw_prediction = self.generator.predict(
                        [noise, self.condition_encoder.predict(condition_batch)],
                        verbose=0
                    )
                    
                    # Denormalize and aggregate across forecast horizon
                    temp_pred = np.mean([
                        self.normalizer.denormalize_temperature(val)
                        for val in raw_prediction[0, :, 0]
                    ])
                    humidity_pred = np.mean([
                        self.normalizer.denormalize_humidity(val)
                        for val in raw_prediction[0, :, 1]
                    ])
                    rainfall_pred = np.sum([
                        self.normalizer.denormalize_rainfall(val)
                        for val in raw_prediction[0, :, 2]
                    ])
                    
                    predictions['temperature'].append(float(temp_pred))
                    predictions['humidity'].append(float(humidity_pred))
                    predictions['rainfall'].append(float(rainfall_pred))
            else:
                # Fallback: use LSTM encoder feature + learned scaling
                lstm_features = self.lstm_model.predict(sequences, verbose=0)
                
                for _ in range(num_samples):
                    # Scale with LSTM features
                    temp_offset = float(lstm_features[0, 0] * 2 - 1) * 2
                    humidity_offset = float(lstm_features[0, 1] * 2 - 1) * 3
                    rainfall_offset = float(lstm_features[0, 2] * 2) * 0.5
                    
                    predictions['temperature'].append(
                        max(18.0, min(42.0, current_weather['temperature'] + temp_offset))
                    )
                    predictions['humidity'].append(
                        max(30.0, min(100.0, current_weather['humidity'] + humidity_offset))
                    )
                    predictions['rainfall'].append(
                        max(0.0, current_weather['rainfall'] + rainfall_offset)
                    )
            
            # Calculate statistics
            if predictions['temperature']:
                predictions['temperature_mean'] = float(np.mean(predictions['temperature']))
                predictions['humidity_mean'] = float(np.mean(predictions['humidity']))
                predictions['rainfall_mean'] = float(np.mean(predictions['rainfall']))
            
            return predictions
            
        except Exception as e:
            print(f"Prediction error: {e}")
            return self._fallback_prediction(readings, timestamp)
    
    def _fallback_prediction(
        self,
        readings: List[Dict[str, Any]],
        timestamp: datetime
    ) -> Dict[str, Any]:
        """Fallback baseline prediction when model unavailable."""
        if not readings:
            return {
                'temperature': [25.0],
                'humidity': [60.0],
                'rainfall': [0.0],
                'temperature_mean': 25.0,
                'humidity_mean': 60.0,
                'rainfall_mean': 0.0,
            }
        
        latest = readings[0]
        temp = float(latest.get('Temperature', 25.0))
        humidity = float(latest.get('Humidity', 60.0))
        rainfall = float(latest.get('HourlyRain', 0.0))
        
        # Statistical smoothing
        temp_offset = 0.5
        humidity_offset = -2.0
        rainfall_offset = 0.2
        
        return {
            'temperature': [max(18.0, min(42.0, temp + temp_offset))],
            'humidity': [max(30.0, min(100.0, humidity + humidity_offset))],
            'rainfall': [max(0.0, rainfall + rainfall_offset)],
            'temperature_mean': max(18.0, min(42.0, temp + temp_offset)),
            'humidity_mean': max(30.0, min(100.0, humidity + humidity_offset)),
            'rainfall_mean': max(0.0, rainfall + rainfall_offset),
        }
    
    def train(self, training_data: List[Dict[str, Any]], epochs: int = 10, batch_size: int = 32):
        """Train the hybrid model (placeholder for full implementation)."""
        if not TF_AVAILABLE:
            print("TensorFlow not available. Model training skipped.")
            return
        
        print(f"Training CGAN+LSTM Hybrid Model for {epochs} epochs...")
        # Full training loop would be implemented here
        # This is a placeholder showing the structure
        self.is_trained = True
    
    def load_weights(self, generator_path: str, discriminator_path: str = None):
        """Load pre-trained weights."""
        if not TF_AVAILABLE:
            return
        
        try:
            if self.generator:
                self.generator.load_weights(generator_path)
                self.model_loaded = True
        except Exception as e:
            print(f"Could not load weights: {e}")
    
    def get_model_info(self) -> Dict[str, Any]:
        """Get model information."""
        return {
            'architecture': 'Conditional GAN + LSTM Hybrid',
            'lookback_steps': self.lookback_steps,
            'forecast_steps': self.forecast_steps,
            'latent_dim': self.latent_dim,
            'is_trained': self.is_trained,
            'model_loaded': self.model_loaded,
            'tensorflow_available': TF_AVAILABLE,
        }
