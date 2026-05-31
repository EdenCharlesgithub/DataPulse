import os
import pandas as pd
import numpy as np
import database as db

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

# CSVs loaded once into module-level cache
_cache = {}


def _load():
    if _cache:
        return
    _cache["orders"] = pd.read_csv(os.path.join(DATA_DIR, "olist_orders_dataset.csv"))
    _cache["payments"] = pd.read_csv(os.path.join(DATA_DIR, "olist_order_payments_dataset.csv"))
    _cache["customers"] = pd.read_csv(os.path.join(DATA_DIR, "olist_customers_dataset.csv"))
    _cache["products"] = pd.read_csv(os.path.join(DATA_DIR, "olist_products_dataset.csv"))
    _cache["items"] = pd.read_csv(os.path.join(DATA_DIR, "olist_order_items_dataset.csv"))
    _cache["reviews"] = pd.read_csv(os.path.join(DATA_DIR, "olist_order_reviews_dataset.csv"))


def _apply_failure(batch, failure_mode, null_col, drop_col):
    if failure_mode == "null_spike":
        idx = batch.sample(frac=0.45).index
        batch = batch.copy()
        batch.loc[idx, null_col] = np.nan
    elif failure_mode == "row_drop":
        batch = batch.sample(frac=0.12)
    elif failure_mode == "schema_change":
        batch = batch.drop(columns=[drop_col], errors="ignore")
    return batch


class OrdersPipeline:
    name = "orders"

    def run(self, failure_mode=None):
        _load()
        df = (
            _cache["orders"]
            .merge(
                _cache["payments"][["order_id", "payment_type", "payment_value"]],
                on="order_id",
                how="left",
            )
            .merge(
                _cache["customers"][["customer_id", "customer_city", "customer_state"]],
                on="customer_id",
                how="left",
            )
        )
        df = df[
            [
                "order_id",
                "customer_id",
                "order_status",
                "order_purchase_timestamp",
                "payment_type",
                "payment_value",
                "customer_city",
                "customer_state",
            ]
        ]
        batch = df.sample(n=min(300, len(df)))
        batch = _apply_failure(batch, failure_mode, null_col="payment_value", drop_col="customer_id")
        db.log_run(self.name, len(batch), "success")
        return batch


class ProductsPipeline:
    name = "products"

    def run(self, failure_mode=None):
        _load()
        df = _cache["products"].merge(
            _cache["items"][["product_id", "price", "freight_value", "seller_id"]],
            on="product_id",
            how="left",
        )
        df = df[
            [
                "product_id",
                "product_category_name",
                "product_weight_g",
                "product_length_cm",
                "product_height_cm",
                "price",
                "freight_value",
                "seller_id",
            ]
        ]
        batch = df.sample(n=min(200, len(df)))
        batch = _apply_failure(batch, failure_mode, null_col="product_category_name", drop_col="product_weight_g")
        db.log_run(self.name, len(batch), "success")
        return batch


class ReviewsPipeline:
    name = "reviews"

    def run(self, failure_mode=None):
        _load()
        df = _cache["reviews"][
            [
                "review_id",
                "order_id",
                "review_score",
                "review_comment_title",
                "review_comment_message",
                "review_creation_date",
            ]
        ].copy()
        batch = df.sample(n=min(300, len(df)))
        batch = _apply_failure(batch, failure_mode, null_col="review_score", drop_col="review_score")
        db.log_run(self.name, len(batch), "success")
        return batch
