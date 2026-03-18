"""Model Training and Utilities for CGAN+LSTM Weather Predictor.

This module provides utilities for:
- Data preprocessing and sequence generation
- Model training loop management
- Evaluation metrics
- Model serialization/loading
"""

import numpy as np
from typing import Tuple, List, Dict, Any, Optional
from pathlib import Path
import json
import warnings

warnings.filterwarnings('ignore')

try:
    import tensorflow as tf
    from tensorflow import keras
    TF_AVAILABLE = True
except ImportError:
    TF_AVAILABLE = False


class WeatherDataGenerator:
    """Generate training sequences from historical weather data."""
    
    def __init__(self, lookback_steps: int = 24, forecast_steps: int = 24, batch_size: int = 32):
        """
        Initialize data generator.
        
        Args:
            lookback_steps: Number of historical steps to use as input
            forecast_steps: Number of future steps to predict
            batch_size: Batch size for training
        """
        self.lookback_steps = lookback_steps
        self.forecast_steps = forecast_steps
        self.batch_size = batch_size
    
    def create_sequences(
        self,
        temperatures: np.ndarray,
        humidities: np.ndarray,
        rainfalls: np.ndarray,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        Create input-output sequences from time series data.
        
        Args:
            temperatures: Array of normalized temperatures
            humidities: Array of normalized humidities
            rainfalls: Array of normalized rainfalls
            
        Returns:
            Tuple of (input_sequences, output_sequences)
        """
        X, y = [], []
        
        total_length = self.lookback_steps + self.forecast_steps
        
        for i in range(len(temperatures) - total_length):
            # Input: lookback_steps historical data
            input_seq = np.column_stack([
                temperatures[i:i + self.lookback_steps],
                humidities[i:i + self.lookback_steps],
                rainfalls[i:i + self.lookback_steps],
            ])
            X.append(input_seq)
            
            # Output: forecast_steps future data
            output_seq = np.column_stack([
                temperatures[i + self.lookback_steps:i + total_length],
                humidities[i + self.lookback_steps:i + total_length],
                rainfalls[i + self.lookback_steps:i + total_length],
            ])
            y.append(output_seq)
        
        return np.array(X), np.array(y)
    
    def generate_batches(
        self,
        X: np.ndarray,
        y: np.ndarray,
        shuffle: bool = True
    ):
        """Generate batches of training data."""
        indices = np.arange(len(X))
        
        if shuffle:
            np.random.shuffle(indices)
        
        for i in range(0, len(X), self.batch_size):
            batch_indices = indices[i:i + self.batch_size]
            yield X[batch_indices], y[batch_indices]


class ModelTrainer:
    """Training manager for CGAN+LSTM hybrid model."""
    
    def __init__(self, model_instance):
        """
        Initialize trainer.
        
        Args:
            model_instance: Instance of ConditionalGANLSTMWeatherModel
        """
        self.model = model_instance
        self.training_history = {
            'epoch': [],
            'generator_loss': [],
            'discriminator_loss': [],
            'discriminator_acc': [],
        }
    
    def train_epoch(
        self,
        X_train: np.ndarray,
        conditions: np.ndarray,
        batch_size: int = 32,
        verbose: int = 0
    ) -> Dict[str, float]:
        """
        Train for one epoch using adversarial training.
        
        Args:
            X_train: Training sequences (B, lookback_steps, 3)
            conditions: Condition vectors (B, condition_dim)
            batch_size: Batch size
            verbose: Verbosity level
            
        Returns:
            Dictionary with loss metrics
        """
        if not TF_AVAILABLE or not self.model.combined_model:
            return {}
        
        metrics = {
            'generator_loss': 0.0,
            'discriminator_loss': 0.0,
            'discriminator_acc': 0.0,
        }
        
        num_batches = max(1, len(X_train) // batch_size)
        
        for i in range(num_batches):
            start_idx = i * batch_size
            end_idx = min((i + 1) * batch_size, len(X_train))
            
            X_batch = X_train[start_idx:end_idx]
            cond_batch = conditions[start_idx:end_idx]
            
            if len(X_batch) == 0:
                continue
            
            # Generate fake samples
            noise = np.random.normal(0, 1, (len(X_batch), self.model.latent_dim))
            
            # Train discriminator on real data
            y_real = np.ones((len(X_batch), 1))
            
            # Train discriminator
            if self.model.discriminator and self.model.generator:
                d_loss_real, d_acc_real = self.model.discriminator.train_on_batch(
                    [X_batch, cond_batch], y_real
                )
                
                # Generate fake samples
                fake_data = self.model.generator.predict([noise, cond_batch], verbose=0)
                y_fake = np.zeros((len(X_batch), 1))
                
                d_loss_fake, d_acc_fake = self.model.discriminator.train_on_batch(
                    [fake_data, cond_batch], y_fake
                )
                
                # Train generator
                noise = np.random.normal(0, 1, (len(X_batch), self.model.latent_dim))
                y_combined = np.ones((len(X_batch), 1))
                
                g_loss = self.model.combined_model.train_on_batch(
                    [noise, cond_batch], y_combined
                )
                
                metrics['generator_loss'] += g_loss
                metrics['discriminator_loss'] += (d_loss_real + d_loss_fake) / 2
                metrics['discriminator_acc'] += (d_acc_real + d_acc_fake) / 2
        
        # Average metrics
        for key in metrics:
            metrics[key] /= num_batches
        
        return metrics
    
    def train(
        self,
        X_train: np.ndarray,
        conditions: np.ndarray,
        epochs: int = 10,
        batch_size: int = 32,
        validation_split: float = 0.1,
        verbose: int = 1
    ) -> Dict[str, List]:
        """
        Full training loop.
        
        Args:
            X_train: Training sequences
            conditions: Condition vectors
            epochs: Number of epochs
            batch_size: Batch size
            validation_split: Fraction of data for validation
            verbose: Verbosity level
            
        Returns:
            Training history
        """
        # Split data
        split_idx = int(len(X_train) * (1 - validation_split))
        X_train_split = X_train[:split_idx]
        X_val = X_train[split_idx:]
        cond_train = conditions[:split_idx]
        cond_val = conditions[split_idx:]
        
        for epoch in range(epochs):
            metrics = self.train_epoch(
                X_train_split, cond_train, batch_size, verbose=0
            )
            
            self.training_history['epoch'].append(epoch)
            self.training_history['generator_loss'].append(metrics.get('generator_loss', 0))
            self.training_history['discriminator_loss'].append(metrics.get('discriminator_loss', 0))
            self.training_history['discriminator_acc'].append(metrics.get('discriminator_acc', 0))
            
            if verbose > 0 and (epoch + 1) % max(1, epochs // 10) == 0:
                print(f"Epoch {epoch + 1}/{epochs} - "
                      f"G Loss: {metrics.get('generator_loss', 0):.4f}, "
                      f"D Loss: {metrics.get('discriminator_loss', 0):.4f}, "
                      f"D Acc: {metrics.get('discriminator_acc', 0):.4f}")
        
        if verbose > 0:
            print("Training completed!")
        
        return self.training_history


class ModelEvaluator:
    """Evaluation metrics for weather predictions."""
    
    @staticmethod
    def mae(y_true: np.ndarray, y_pred: np.ndarray) -> float:
        """Mean Absolute Error."""
        return float(np.mean(np.abs(y_true - y_pred)))
    
    @staticmethod
    def rmse(y_true: np.ndarray, y_pred: np.ndarray) -> float:
        """Root Mean Square Error."""
        return float(np.sqrt(np.mean((y_true - y_pred) ** 2)))
    
    @staticmethod
    def mape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
        """Mean Absolute Percentage Error."""
        mask = y_true != 0
        return float(np.mean(np.abs((y_true[mask] - y_pred[mask]) / y_true[mask])) * 100)
    
    @staticmethod
    def directional_accuracy(y_true: np.ndarray, y_pred: np.ndarray) -> float:
        """Proportion of correct directional predictions."""
        if len(y_true) < 2:
            return 0.0
        
        true_direction = np.diff(y_true) > 0
        pred_direction = np.diff(y_pred) > 0
        
        correct = np.sum(true_direction == pred_direction)
        return float(correct / len(true_direction) * 100)
    
    @staticmethod
    def evaluate_predictions(
        y_true: np.ndarray,
        y_pred: np.ndarray,
        prediction_type: str = "temperature"
    ) -> Dict[str, float]:
        """
        Comprehensive evaluation.
        
        Args:
            y_true: True values
            y_pred: Predicted values
            prediction_type: Type of prediction (temperature, humidity, rainfall)
            
        Returns:
            Dictionary with evaluation metrics
        """
        return {
            f"{prediction_type}_mae": ModelEvaluator.mae(y_true, y_pred),
            f"{prediction_type}_rmse": ModelEvaluator.rmse(y_true, y_pred),
            f"{prediction_type}_mape": ModelEvaluator.mape(y_true, y_pred),
            f"{prediction_type}_directional_accuracy": ModelEvaluator.directional_accuracy(y_true, y_pred),
        }


class ModelCheckpoint:
    """Save and load model checkpoints."""
    
    def __init__(self, checkpoint_dir: str = "./model_checkpoints"):
        """Initialize checkpoint manager."""
        self.checkpoint_dir = Path(checkpoint_dir)
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)
    
    def save_generator(self, model_instance, epoch: int = None):
        """Save generator weights and metadata."""
        if not model_instance.generator:
            return
        
        suffix = f"_epoch{epoch}" if epoch is not None else ""
        generator_path = self.checkpoint_dir / f"generator{suffix}.weights.h5"
        
        try:
            model_instance.generator.save_weights(str(generator_path))
            
            # Save metadata
            metadata = {
                'model_info': model_instance.get_model_info(),
                'timestamp': str(__import__('datetime').datetime.now()),
            }
            
            metadata_path = self.checkpoint_dir / f"generator{suffix}_metadata.json"
            with open(metadata_path, 'w') as f:
                json.dump(metadata, f, indent=2)
            
            print(f"Saved generator to {generator_path}")
        except Exception as e:
            print(f"Could not save generator: {e}")
    
    def load_generator(self, model_instance, epoch: int = None):
        """Load generator weights."""
        suffix = f"_epoch{epoch}" if epoch is not None else ""
        generator_path = self.checkpoint_dir / f"generator{suffix}.weights.h5"
        
        if generator_path.exists():
            try:
                model_instance.load_weights(str(generator_path))
                print(f"Loaded generator from {generator_path}")
            except Exception as e:
                print(f"Could not load generator: {e}")
        else:
            print(f"Checkpoint {generator_path} not found")
