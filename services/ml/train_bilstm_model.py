import argparse

from train_sequence_models import train_and_eval


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train and evaluate biLSTM model.")
    parser.add_argument(
        "--show-plots",
        action="store_true",
        help="Display training/evaluation plots interactively after saving them.",
    )
    parser.add_argument(
        "--disable-class-weight",
        action="store_true",
        help="Disable class weighting for imbalanced-class mitigation.",
    )
    parser.add_argument(
        "--oversample-train",
        action="store_true",
        help="Oversample minority classes in the training split before fitting.",
    )
    args = parser.parse_args()
    train_and_eval(
        ("bilstm",),
        show_plots=args.show_plots,
        use_class_weight=not args.disable_class_weight,
        oversample_train=args.oversample_train,
    )
