"use client";

import { Chart as ChartJS, Tooltip, CategoryScale, LinearScale, PointElement, LineElement, TimeScale} from 'chart.js'
import { Line } from "react-chartjs-2";
import ChartDataLabels from 'chartjs-plugin-datalabels';
import zoomPlugin from 'chartjs-plugin-zoom';
import 'chartjs-adapter-moment';

import { mankkooColors } from "@/app/colors";
import EmptyState from "@/components/elements/EmptyState";

ChartJS.register(zoomPlugin, Tooltip, ChartDataLabels, LinearScale, CategoryScale, PointElement, LineElement, TimeScale);

export default function LineChart({x, y, seriesName}: {x?: string[], y?: number[], seriesName?: string}) {

    if (!x?.length || !y?.length) return <EmptyState />

    const lineChartData = {
        labels: x,
        datasets: [{
          label: seriesName,
          data: y,
          fill: true,
          backgroundColor: mankkooColors[0],
          borderColor: mankkooColors[0],
          pointBorderColor: mankkooColors[0],
          pointBackgroundColor: mankkooColors[0],
          tension: 0.1
        }]
      };

    return (
        <div style={{height: "600px", width: "100%"}}>
            <Line
                data={lineChartData}
                options={{
                    responsive: true,
                    maintainAspectRatio: false,
                    elements: {
                      point:{
                          radius: 0
                      }
                    },
                    scales: {
                      x: {
                          type: 'time',
                          time: {
                              unit: 'month',
                              tooltipFormat: 'DD-MM-YYYY'
                          }
                      }
                    },
                    plugins: {
                        datalabels: {
                          display: false
                        },
                        zoom: {
                            zoom: {
                              wheel: {
                                enabled: true,
                                modifierKey: 'ctrl'
                              },
                              pinch: {
                                enabled: true,
                              },
                              mode: 'x',
                            }
                          }
                    }
                }}
            />
        </div>
    )
}
