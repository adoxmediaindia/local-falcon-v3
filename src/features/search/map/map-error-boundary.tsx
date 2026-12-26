"use client";

import React from "react";
import { ErrorState } from "@/components/common/error-state";

interface MapErrorBoundaryProps {
  title: string;
  description: string;
  retryLabel: string;
  children: React.ReactNode;
}

interface MapErrorBoundaryState {
  hasError: boolean;
  message: string | null;
}

export class MapErrorBoundary extends React.Component<
  MapErrorBoundaryProps,
  MapErrorBoundaryState
> {
  constructor(props: MapErrorBoundaryProps) {
    super(props);
    this.state = { hasError: false, message: null };
  }

  static getDerivedStateFromError(error: Error): MapErrorBoundaryState {
    return {
      hasError: true,
      message: error.message || null,
    };
  }

  handleRetry = () => {
    this.setState({ hasError: false, message: null });
  };

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex h-full min-h-[420px] items-center justify-center rounded-xl border border-border bg-card p-6">
          <ErrorState
            title={this.props.title}
            description={this.state.message ?? this.props.description}
            onRetry={this.handleRetry}
            retryLabel={this.props.retryLabel}
          />
        </div>
      );
    }
    return this.props.children;
  }
}
